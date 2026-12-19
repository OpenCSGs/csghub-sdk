import logging
import os
import tempfile
from http.cookiejar import CookieJar
from pathlib import Path
from typing import Dict, List, Optional, Union

from huggingface_hub.file_download import DryRunFileInfo
from huggingface_hub.utils import filter_repo_objects

from pycsghub import utils
from pycsghub.cache import ModelFileSystemCache, is_same_revision
from pycsghub.constants import DEFAULT_REVISION, REPO_TYPE_MODEL, REPO_TYPES
from pycsghub.errors import NotSupportError
from pycsghub.file_download import http_get
from pycsghub.utils import get_cache_dir, get_endpoint, get_file_download_url, model_id_to_group_owner_name, \
    pack_repo_file_info

logger = logging.getLogger(__name__)


def snapshot_download(
        repo_id: str,
        *,
        repo_type: Optional[str] = None,
        revision: Optional[str] = DEFAULT_REVISION,
        cache_dir: Union[str, Path, None] = None,
        local_dir: Union[str, Path, None] = None,
        local_files_only: Optional[bool] = False,
        cookies: Optional[CookieJar] = None,
        allow_patterns: Optional[Union[List[str], str]] = None,
        ignore_patterns: Optional[Union[List[str], str]] = None,
        headers: Optional[Dict[str, str]] = None,
        endpoint: Optional[str] = None,
        token: Optional[str] = None,
        source: Optional[str] = None,
        dry_run: Optional[bool] = False,
        force_download: Optional[bool] = False,
        max_workers: Optional[int] = 8,
        quiet: Optional[bool] = False,
) -> Union[str, List[DryRunFileInfo]]:
    if repo_type is None:
        repo_type = REPO_TYPE_MODEL
    if revision is None:
        revision = DEFAULT_REVISION
    if repo_type not in REPO_TYPES:
        raise ValueError(f"Invalid repo type: {repo_type}. Accepted repo types are: {str(REPO_TYPES)}")
    
    if cache_dir is None:
        cache_dir = get_cache_dir(repo_type=repo_type)
    if isinstance(cache_dir, Path):
        cache_dir = str(cache_dir)
    
    temporary_cache_dir = os.path.join(cache_dir, 'temp')
    os.makedirs(temporary_cache_dir, exist_ok=True)
    
    if local_dir is None:
        local_dir = os.path.join(os.getcwd(), repo_id)
    if isinstance(local_dir, Path):
        local_dir = str(local_dir)
    
    group_or_owner, name = model_id_to_group_owner_name(repo_id)
    
    cache = ModelFileSystemCache(cache_dir, group_or_owner, name, local_dir=local_dir)
    
    if local_files_only:
        cached_files = cache.get_cached_files()
        if len(cached_files) == 0:
            raise ValueError(
                    'Cannot find the requested files in the cached path and outgoing'
                    ' traffic has been disabled. To enable model look-ups and downloads'
                    " online, set 'local_files_only' to False.")
        if dry_run:
            cached_revision = revision or DEFAULT_REVISION
            filenames = filter_repo_objects(
                items=(
                    entry["Path"]
                    for entry in cached_files
                    if is_same_revision(entry["Revision"], cached_revision)
                ),
                allow_patterns=allow_patterns,
                ignore_patterns=ignore_patterns,
            )
            infos = []
            for filename in filenames:
                local_path = os.path.join(cache.get_root_location(), filename)
                try:
                    file_size = os.path.getsize(local_path)
                except (FileNotFoundError, NotADirectoryError):
                    continue
                infos.append(
                    DryRunFileInfo(
                        commit_hash=cached_revision,
                        file_size=file_size,
                        filename=filename,
                        local_path=local_path,
                        is_cached=True,
                        will_download=False,
                    )
                )
            return infos
        root_location = cache.get_root_location()
        if not any(
            (
                is_same_revision(entry["Revision"], revision)
                or is_same_revision(entry.get("CommitSHA", ""), revision)
            )
            and os.path.exists(os.path.join(root_location, entry["Path"]))
            for entry in cached_files
        ):
            raise ValueError(
                    f"Cannot find any cached file of revision '{revision}' in '{root_location}' and outgoing"
                    " traffic has been disabled. To enable model look-ups and downloads"
                    " online, set 'local_files_only' to False.")
        return root_location
    else:
        download_endpoint = get_endpoint(endpoint=endpoint)
        if source == 'xet':
            try:
                import xet_core  # type: ignore
            except Exception:
                raise NotSupportError("xet source requires xet-core library to be installed")
            return os.path.join(cache_dir, group_or_owner, name)
        # make headers
        # todo need to add cookies？
        repo_info = utils.get_repo_info(repo_id,
                                        repo_type=repo_type,
                                        revision=revision,
                                        token=token,
                                        endpoint=download_endpoint,
                                        source=source,
                                        files_metadata=bool(dry_run))
        
        assert repo_info.sha is not None, "Repo info returned from server must have a revision sha."
        assert repo_info.siblings is not None, "Repo info returned from server must have a siblings list."
        repo_files = list(
                filter_repo_objects(
                        items=[f.rfilename for f in repo_info.siblings],
                        allow_patterns=allow_patterns,
                        ignore_patterns=ignore_patterns,
                )
        )
        
        if dry_run:
            infos = []
            sizes = {sibling.rfilename: sibling.size or 0 for sibling in repo_info.siblings}
            for filename in repo_files:
                cached = cache.exists(pack_repo_file_info(filename, revision, commit_sha=repo_info.sha))
                infos.append(DryRunFileInfo(
                    commit_hash=repo_info.sha,
                    file_size=sizes[filename],
                    filename=filename,
                    local_path=os.path.join(cache.get_root_location(), filename) if cached else "",
                    is_cached=cached,
                    will_download=bool(force_download) or not cached,
                ))
            return infos
        
        with tempfile.TemporaryDirectory(dir=temporary_cache_dir) as temp_cache_dir:
            def _download_one(repo_file: str):
                repo_file_info = pack_repo_file_info(repo_file, revision, commit_sha=repo_info.sha)
                if not force_download and cache.exists(repo_file_info):
                    file_name = os.path.basename(repo_file_info['Path'])
                    logger.info(f"File {file_name} already in '{cache.get_root_location()}', skip downloading!")
                    return
                url = get_file_download_url(
                        repo_id=repo_id,
                        file_path=repo_file,
                        repo_type=repo_type,
                        revision=repo_info.sha,
                        endpoint=download_endpoint,
                        source=source)
                logger.debug(f"Downloading {repo_file} from {url}")
                http_get(
                        url=url,
                        local_dir=temp_cache_dir,
                        file_name=repo_file,
                        headers=headers,
                        cookies=cookies,
                        token=token,
                        quiet=quiet)
                temp_file = os.path.join(temp_cache_dir, repo_file)
                savedFile = cache.put_file(repo_file_info, temp_file)
                logger.info(f"Saved file to '{savedFile}'")
            
            if max_workers and max_workers > 1:
                from concurrent.futures import ThreadPoolExecutor, as_completed
                with ThreadPoolExecutor(max_workers=max_workers) as ex:
                    futures = {ex.submit(_download_one, f): f for f in repo_files}
                    for future in as_completed(futures):
                        try:
                            future.result()
                        except Exception as exc:
                            # Re-raise exception from thread
                            raise exc
            else:
                for f in repo_files:
                    _download_one(f)
        
        cache.save_model_version(revision_info={'Revision': revision})
        return os.path.join(cache.get_root_location())
