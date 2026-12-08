import os
import logging
import threading
import time
from pathlib import Path
from tqdm.auto import tqdm
from typing import Optional, Union, List
from pycsghub.cmd.repo_types import RepoType
from pycsghub.utils import check_repo_type
from pycsghub.constants import REPO_TYPE_MODEL, REPO_TYPE_DATASET, REPO_TYPE_SPACE, REPO_TYPE_CODE, REPO_TYPE_MCPSERVER, REPO_TYPE_SKILL
from pycsghub.utils import get_endpoint
from .path import filter_repo_objects
from .local_folder import get_local_upload_paths, get_upload_target, read_upload_metadata
from .workers import _worker_job
from .status import LargeUploadStatus
from .consts import DEFAULT_IGNORE_PATTERNS
from pycsghub.csghub_api import CsgHubApi
from pycsghub.constants import DEFAULT_REVISION
import os
import signal
import shutil
from .local_folder import cache_path, cache_csghub

logger = logging.getLogger(__name__)

def upload_large_folder_internal(
    repo_id: str,
    local_path: str,
    repo_type: RepoType,
    revision: str,
    endpoint: str,
    token: str,
    allow_patterns: Optional[Union[List[str], str]],
    ignore_patterns: Optional[Union[List[str], str]],
    num_workers: Optional[int],
    print_report: bool,
    print_report_every: int,
):
    try:
        folder_path = Path(local_path).expanduser().resolve()
        if not folder_path.is_dir():
            raise ValueError(f"provided path '{local_path}' is not a directory")
        
        check_repo_type(repo_type=repo_type)
        
        api_endpoint = get_endpoint(endpoint=endpoint)

        if ignore_patterns is None:
            ignore_patterns = []
        elif isinstance(ignore_patterns, str):
            ignore_patterns = [ignore_patterns]
        ignore_patterns += DEFAULT_IGNORE_PATTERNS
        
        if num_workers is None:
            nb_cores = os.cpu_count() or 1
            num_workers = max(nb_cores - 2, 2)
        
        api = CsgHubApi()
        
        create_repo(api=api, repo_id=repo_id, repo_type=repo_type, revision=revision, endpoint=api_endpoint, token=token)

        filtered_paths_list = filter_repo_objects(
            (path.relative_to(folder_path).as_posix() for path in folder_path.glob("**/*") if path.is_file()),
            allow_patterns=allow_patterns,
            ignore_patterns=ignore_patterns,
        )
        
        target = get_upload_target(api_endpoint, repo_type, repo_id, revision)
        paths_list = [get_local_upload_paths(folder_path, relpath, target) for relpath in filtered_paths_list]
        
        items = [
            (paths, read_upload_metadata(folder_path, paths.path_in_repo, target))
            for paths in tqdm(paths_list, desc=f"recovering from cache metadata from {folder_path}/f{cache_path}")
        ]
        
        logger.info(f"starting {num_workers} worker threads for upload tasks")
        status = LargeUploadStatus(items)
        threads = [
            threading.Thread(
                target=_worker_job,
                kwargs={
                    "status": status,
                    "api": api,
                    "repo_id": repo_id,
                    "repo_type": repo_type,
                    "revision": revision,
                    "endpoint": api_endpoint,
                    "token": token,
                },
            )
            for _ in range(num_workers)
        ]
    
        for thread in threads:
            thread.start()

        if print_report:
            print('\n' + status.current_report())
        last_report_ts = time.time()
        while True:
            time.sleep(1)
            if time.time() - last_report_ts >= print_report_every:
                if print_report:
                    print(status.current_report())
                last_report_ts = time.time()
            if status.is_done():
                logging.info("all files are done and exiting main loop")
                break

        for thread in threads:
            thread.join()

        print(status.current_report())
        logging.info("large folder upload process is complete!")

        clean_path = os.path.join(folder_path, cache_path, cache_csghub)
        if os.path.exists(clean_path):
            try:
                shutil.rmtree(clean_path)
            except Exception as e:
                logging.error(f"failed to remove cache path: {e}")
    except KeyboardInterrupt:
        print("Terminated by Ctrl+C")
        os.kill(os.getpid(), signal.SIGTERM)
        
def create_repo(
    api: CsgHubApi,
    repo_id: str,
    repo_type: str,
    revision: str,
    endpoint: str,
    token: str,
):
    repoExist, branchExist = api.repo_branch_exists(
        repo_id=repo_id, repo_type=repo_type, revision=revision,
        endpoint=endpoint, token=token)

    if not repoExist:
        api.create_new_repo(
            repo_id=repo_id, repo_type=repo_type, revision=revision,
            endpoint=endpoint, token=token)
        logger.info(f"repo {repo_type} {repo_id} created")
        if revision == DEFAULT_REVISION:
            branchExist = True

    if not branchExist:
        api.create_new_branch(
            repo_id=repo_id, repo_type=repo_type, revision=revision,
            endpoint=endpoint, token=token)
