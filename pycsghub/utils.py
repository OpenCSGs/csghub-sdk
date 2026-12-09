from typing import Optional, Union, Dict

from pathlib import Path
import os
from pycsghub.constants import MODEL_ID_SEPARATOR, DEFAULT_CSG_GROUP, DEFAULT_CSGHUB_DOMAIN
from pycsghub.constants import OPERATION_ACTION_API, OPERATION_ACTION_GIT, XNET_API_PATH
from pycsghub.constants import REPO_TYPE_MODEL, REPO_TYPE_DATASET, REPO_TYPE_SPACE, REPO_TYPE_CODE, REPO_TYPE_MCPSERVER, REPO_TYPE_SKILL
from pycsghub.constants import REPO_SOURCE_CSG, REPO_SOURCE_HF, REPO_SOURCE_MS, REPO_SOURCE_XET
import requests
from huggingface_hub.hf_api import ModelInfo, DatasetInfo, SpaceInfo
import urllib
import hashlib
from pycsghub.errors import FileIntegrityError
from pycsghub._token import _get_token_from_file, _get_token_from_environment
from urllib.parse import quote, urlparse
from pycsghub.constants import S3_INTERNAL
import logging
from huggingface_hub.hf_api import ModelInfo as CodeInfo
from huggingface_hub.hf_api import ModelInfo as McpserverInfo
from huggingface_hub.hf_api import ModelInfo as SkillInfo

logger = logging.getLogger(__name__)

def get_session() -> requests.Session:
    session = requests.Session()
    # if constants.HF_HUB_OFFLINE:
    #     session.mount("http://", OfflineAdapter())
    #     session.mount("https://", OfflineAdapter())
    # else:
    #     session.mount("http://", UniqueRequestIdAdapter())
    #     session.mount("https://", UniqueRequestIdAdapter())
    return session


def get_token_to_send(token: Optional[str] = None) -> Optional[str]:
    if token:
        return token
    else:
        return _get_token_from_environment() or _get_token_from_file()


def _validate_token_to_send():
    pass


def build_csg_headers(
    *,
    token: Optional[Union[bool, str]] = None,
    headers: Optional[Dict[str, str]] = None
) -> Dict[str, str]:
    # Get auth token to send
    token_to_send = get_token_to_send(token)
    csg_headers = {}
    # Combine headers
    if token_to_send is not None:
        csg_headers["authorization"] = f"Bearer {token_to_send}"
    if headers is not None:
        csg_headers.update(headers)

    csg_headers["X-OPENCSG-S3-Internal"] = S3_INTERNAL
    csg_headers["Accept-Encoding"] = None
    return csg_headers


def model_id_to_group_owner_name(model_id: str) -> (str, str):
    if MODEL_ID_SEPARATOR in model_id:
        group_or_owner = model_id.split(MODEL_ID_SEPARATOR)[0]
        name = model_id.split(MODEL_ID_SEPARATOR)[1]
    else:
        group_or_owner = DEFAULT_CSG_GROUP
        name = model_id
    return group_or_owner, name


def get_cache_dir(model_id: Optional[str] = None, repo_type: Optional[str] = None) -> Union[str, Path]:
    """cache dir precedence:
        function parameter > environment > ~/.cache/csg/hub

    Args:
        model_id (str, optional): The model id.
        repo_type (str, optional): The repo type

    Returns:
        str: the model_id dir if model_id not None, otherwise cache root dir.
    """
    default_cache_dir = get_default_cache_dir()
    sub_dir = 'hub'
    if repo_type == REPO_TYPE_DATASET:
        sub_dir = 'dataset'
    base_path = os.getenv('CSGHUB_CACHE', os.path.join(default_cache_dir, sub_dir))
    return base_path if model_id is None else os.path.join(
        base_path, model_id + '/')


def get_default_cache_dir() -> Path:
    """
    default base dir: '~/.cache/csg'
    """
    default_cache_dir = Path.home().joinpath('.cache', 'csg')
    return default_cache_dir


def get_repo_info(
    repo_id: str,
    *,
    revision: Optional[str] = None,
    repo_type: Optional[str] = None,
    timeout: Optional[float] = None,
    files_metadata: bool = False,
    token: Union[bool, str, None] = None,
    endpoint: Optional[str] = None,
    source: Optional[str] = None,
) -> Union[ModelInfo, DatasetInfo, SpaceInfo]:
    """
    Get the info object for a given repo of a given type.

    Args:
        repo_id (`str`):
            A namespace (user or an organization) and a repo name separated
            by a `/`.
        revision (`str`, *optional*):
            The revision of the repository from which to get the
            information.
        repo_type (`str`, *optional*):
            Set to `"dataset"` or `"space"` if getting repository info from a dataset or a space,
            `None` or `"model"` if getting repository info from a model. Default is `None`.
        timeout (`float`, *optional*):
            Whether to set a timeout for the request to the Hub.
        files_metadata (`bool`, *optional*):
            Whether or not to retrieve metadata for files in the repository
            (size, LFS metadata, etc). Defaults to `False`.
        token (Union[bool, str, None], optional):
            A valid user access token (string). Defaults to the locally saved
            token.

    Returns:
        `Union[SpaceInfo, DatasetInfo, ModelInfo]`: The repository information, as a
        [`huggingface_hub.hf_api.DatasetInfo`], [`huggingface_hub.hf_api.ModelInfo`]
        or [`huggingface_hub.hf_api.SpaceInfo`] object.

    <Tip>

    Raises the following errors:

        - [`~utils.RepositoryNotFoundError`]
          If the repository to download from cannot be found. This may be because it doesn't exist,
          or because it is set to `private` and you do not have access.
        - [`~utils.RevisionNotFoundError`]
          If the revision to download from cannot be found.

    </Tip>
    """
    if repo_type is None or repo_type == REPO_TYPE_MODEL:
        method = model_info
    elif repo_type == REPO_TYPE_DATASET:
        method = dataset_info
    elif repo_type == REPO_TYPE_SPACE:
        method = space_info
    elif repo_type == REPO_TYPE_CODE:
        method = code_info
    elif repo_type == REPO_TYPE_MCPSERVER:
        method = mcpserver_info
    elif repo_type == REPO_TYPE_SKILL:
        method = skill_info
    else:
        raise ValueError(f"Unsupported repo type {repo_type}.")

    logger.debug(f"get repo info {repo_id} {revision} {repo_type} {token} {endpoint} {source}")

    return method(
        repo_id,
        revision=revision,
        token=token,
        timeout=timeout,
        files_metadata=files_metadata,
        endpoint=endpoint,
        source=source,
    )


def dataset_info(
    repo_id: str,
    *,
    revision: Optional[str] = None,
    timeout: Optional[float] = None,
    files_metadata: bool = False,
    token: Union[bool, str, None] = None,
    endpoint: Optional[str] = None,
    source: Optional[str] = None,
) -> DatasetInfo:
    """
    Get info on one specific dataset on opencsg.com.

    Dataset can be private if you pass an acceptable token.

    Args:
        repo_id (`str`):
            A namespace (user or an organization) and a repo name separated
            by a `/`.
        revision (`str`, *optional*):
            The revision of the dataset repository from which to get the
            information.
        timeout (`float`, *optional*):
            Whether to set a timeout for the request to the Hub.
        files_metadata (`bool`, *optional*):
            Whether or not to retrieve metadata for files in the repository
            (size, LFS metadata, etc). Defaults to `False`.
        token (Union[bool, str, None], optional):
            A valid user access token (string). Defaults to the locally saved
            token, which is the recommended method for authentication.
            To disable authentication, pass `False`.

    Returns:
        [`hf_api.DatasetInfo`]: The dataset repository information.

    <Tip>

    Raises the following errors:

        - [`~utils.RepositoryNotFoundError`]
            If the repository to download from cannot be found. This may be because it doesn't exist,
            or because it is set to `private` and you do not have access.
        - [`~utils.RevisionNotFoundError`]
            If the revision to download from cannot be found.

    </Tip>
    """
    headers = build_csg_headers(token=token)
    path = get_repo_meta_path(repo_type=REPO_TYPE_DATASET, 
                              repo_id=repo_id, 
                              revision=revision, 
                              endpoint=endpoint,
                              source=source)
    params = {}
    if files_metadata:
        params["blobs"] = True
    r = requests.get(path, headers=headers, timeout=timeout, params=params)
    if r.status_code != 200:
        logger.error(f"get dataset meta info from {path} response: {r.text}")
    r.raise_for_status()
    data = r.json()
    return DatasetInfo(**data)

def space_info(
    repo_id: str,
    *,
    revision: Optional[str] = None,
    timeout: Optional[float] = None,
    files_metadata: bool = False,
    token: Union[bool, str, None] = None,
    endpoint: Optional[str] = None,
    source: Optional[str] = None,
) -> SpaceInfo:
    """
    Get info on one specific space on opencsg.com.

    Space can be private if you pass an acceptable token.

    Args:
        repo_id (`str`):
            A namespace (user or an organization) and a repo name separated
            by a `/`.
        revision (`str`, *optional*):
            The revision of the space repository from which to get the
            information.
        timeout (`float`, *optional*):
            Whether to set a timeout for the request to the Hub.
        files_metadata (`bool`, *optional*):
            Whether or not to retrieve metadata for files in the repository
            (size, LFS metadata, etc). Defaults to `False`.
        token (Union[bool, str, None], optional):
            A valid user access token (string). Defaults to the locally saved
            token, which is the recommended method for authentication.
            To disable authentication, pass `False`.

    Returns:
        [`~hf_api.SpaceInfo`]: The space repository information.

    <Tip>

    Raises the following errors:

        - [`~utils.RepositoryNotFoundError`]
            If the repository to download from cannot be found. This may be because it doesn't exist,
            or because it is set to `private` and you do not have access.
        - [`~utils.RevisionNotFoundError`]
            If the revision to download from cannot be found.

    </Tip>
    """
    headers = build_csg_headers(token=token)
    path = get_repo_meta_path(repo_type=REPO_TYPE_SPACE, 
                              repo_id=repo_id, 
                              revision=revision, 
                              endpoint=endpoint,
                              source=source)
    params = {}
    if files_metadata:
        params["blobs"] = True
    r = requests.get(path, headers=headers, timeout=timeout, params=params)
    if r.status_code != 200:
        logger.error(f"get space meta info from {path} response: {r.text}")
    r.raise_for_status()
    data = r.json()
    return SpaceInfo(**data)

def model_info(
    repo_id: str,
    *,
    revision: Optional[str] = None,
    timeout: Optional[float] = None,
    securityStatus: Optional[bool] = None,
    files_metadata: bool = False,
    token: Union[bool, str, None] = None,
    endpoint: Optional[str] = None,
    source: Optional[str] = None,
) -> ModelInfo:
    """
    Note: It is a huggingface method moved here to adjust csghub server response.
    Get info on one specific model on opencsg.com

    Model can be private if you pass an acceptable token or are logged in.

    Args:
        repo_id (`str`):
            A namespace (user or an organization) and a repo name separated
            by a `/`.
        revision (`str`, *optional*):
            The revision of the model repository from which to get the
            information.
        timeout (`float`, *optional*):
            Whether to set a timeout for the request to the Hub.
        securityStatus (`bool`, *optional*):
            Whether to retrieve the security status from the model
            repository as well.
        files_metadata (`bool`, *optional*):
            Whether or not to retrieve metadata for files in the repository
            (size, LFS metadata, etc). Defaults to `False`.
        token (Union[bool, str, None], optional):
            A valid user access token (string). Used to build csghub server request
            header.

    Returns:
        [`huggingface_hub.hf_api.ModelInfo`]: The model repository information.

    <Tip>

    Raises the following errors:

        - [`~utils.RepositoryNotFoundError`]
          If the repository to download from cannot be found. This may be because it doesn't exist,
          or because it is set to `private` and you do not have access.
        - [`~utils.RevisionNotFoundError`]
          If the revision to download from cannot be found.

    </Tip>
    """
    headers = build_csg_headers(token=token)
    path = get_repo_meta_path(repo_type=REPO_TYPE_MODEL, 
                              repo_id=repo_id, 
                              revision=revision, 
                              endpoint=endpoint,
                              source=source)
    params = {}
    if securityStatus:
        params["securityStatus"] = True
    if files_metadata:
        params["blobs"] = True
    r = requests.get(path, headers=headers, timeout=timeout, params=params)
    if r.status_code != 200:
        logger.error(f"get model meta info from {path} response: {r.text}")
    r.raise_for_status()
    data = r.json()
    return ModelInfo(**data)

def code_info(
    repo_id: str,
    *,
    revision: Optional[str] = None,
    timeout: Optional[float] = None,
    securityStatus: Optional[bool] = None,
    files_metadata: bool = False,
    token: Union[bool, str, None] = None,
    endpoint: Optional[str] = None,
    source: Optional[str] = None,
) -> ModelInfo:
    headers = build_csg_headers(token=token)
    path = get_repo_meta_path(repo_type=REPO_TYPE_CODE, 
                              repo_id=repo_id, 
                              revision=revision, 
                              endpoint=endpoint,
                              source=source)
    params = {}
    if securityStatus:
        params["securityStatus"] = True
    if files_metadata:
        params["blobs"] = True
    r = requests.get(path, headers=headers, timeout=timeout, params=params)
    if r.status_code != 200:
        logger.error(f"get code meta info from {path} response: {r.text}")
    r.raise_for_status()
    data = r.json()
    return CodeInfo(**data)

def mcpserver_info(
    repo_id: str,
    *,
    revision: Optional[str] = None,
    timeout: Optional[float] = None,
    securityStatus: Optional[bool] = None,
    files_metadata: bool = False,
    token: Union[bool, str, None] = None,
    endpoint: Optional[str] = None,
    source: Optional[str] = None,
) -> ModelInfo:
    headers = build_csg_headers(token=token)
    path = get_repo_meta_path(repo_type=REPO_TYPE_MCPSERVER,
                              repo_id=repo_id, 
                              revision=revision, 
                              endpoint=endpoint,
                              source=source)
    params = {}
    if securityStatus:
        params["securityStatus"] = True
    if files_metadata:
        params["blobs"] = True
    r = requests.get(path, headers=headers, timeout=timeout, params=params)
    if r.status_code != 200:
        logger.error(f"get mcpserver meta info from {path} response: {r.text}")
    r.raise_for_status()
    data = r.json()
    return McpserverInfo(**data)

def skill_info(
    repo_id: str,
    *,
    revision: Optional[str] = None,
    timeout: Optional[float] = None,
    securityStatus: Optional[bool] = None,
    files_metadata: bool = False,
    token: Union[bool, str, None] = None,
    endpoint: Optional[str] = None,
    source: Optional[str] = None,
) -> SkillInfo:
    headers = build_csg_headers(token=token)
    path = get_repo_meta_path(repo_type=REPO_TYPE_SKILL,
                              repo_id=repo_id,
                              revision=revision,
                              endpoint=endpoint,
                              source=source)
    params = {}
    if securityStatus:
        params["securityStatus"] = True
    if files_metadata:
        params["blobs"] = True
    r = requests.get(path, headers=headers, timeout=timeout, params=params)
    if r.status_code != 200:
        logger.error(f"get skill meta info from {path} response: {r.text}")
    r.raise_for_status()
    data = r.json()
    return SkillInfo(**data)

def get_repo_meta_path(
    repo_type: str, 
    repo_id: str, 
    revision: Optional[str] = None,
    endpoint: Optional[str] = None,
    source: Optional[str] = None,
) -> str:
    check_repo_type(repo_type=repo_type)
    
    if source not in (REPO_SOURCE_CSG, REPO_SOURCE_HF, REPO_SOURCE_MS, REPO_SOURCE_XET) and source is not None:
        raise ValueError("source must be one of 'csg', 'hf', 'ms' or 'xet'")
    
    src_prefix = REPO_SOURCE_CSG if source is None else source
    path = (
        f"{endpoint}/{src_prefix}/api/{repo_type}s/{repo_id}/revision/main"
        if revision is None
        else f"{endpoint}/{src_prefix}/api/{repo_type}s/{repo_id}/revision/{quote(revision, safe='')}"
    )
    return path


def get_file_download_url(
    repo_id: str,
    file_path: str,
    revision: str,
    repo_type: Optional[str] = None,
    endpoint: Optional[str] = None,
    source: Optional[str] = None,
) -> str:
    """Format file download url according to `repo_id`, `revision` and `file_path`.
    Args:
        repo_id (str): The repo_id.
        file_path (str): File path
        revision (str): File revision.

    Returns:
        str: The file url.
    """
    check_repo_type(repo_type=repo_type)

    file_path = urllib.parse.quote(file_path)
    revision = urllib.parse.quote(revision)
    src_prefix = REPO_SOURCE_CSG if source is None else source
    
    download_url_template = '{endpoint}/{src_prefix}/{repo_id}/resolve/{revision}/{file_path}'
    if repo_type != REPO_TYPE_MODEL:
        download_url_template = '{endpoint}/{src_prefix}/{repo_type_prefix}/{repo_id}/resolve/{revision}/{file_path}'
    
    return download_url_template.format(
        endpoint=endpoint,
        src_prefix=src_prefix,
        repo_id=repo_id,
        revision=revision,
        file_path=file_path,
        repo_type_prefix=get_repo_url_prefix(repo_type=repo_type),
    )


def get_endpoint(endpoint: Optional[str] = None, operation: Optional[str] = OPERATION_ACTION_API) -> str:
    """Format endpoint to remove trailing slash and add a leading slash if not present.
    Args:
        endpoint (str): The endpoint url.

    Returns:
        str: The formatted endpoint url.
    """
    
    env_csghub_domain = os.getenv('CSGHUB_DOMAIN', None)
    correct_endpoint = None
    if bool(endpoint) and endpoint != DEFAULT_CSGHUB_DOMAIN:
        correct_endpoint = endpoint
    elif bool(env_csghub_domain) and env_csghub_domain != DEFAULT_CSGHUB_DOMAIN:
        correct_endpoint = env_csghub_domain
    else:
        correct_endpoint = DEFAULT_CSGHUB_DOMAIN

    if operation == OPERATION_ACTION_GIT:
        scheme = urlparse(correct_endpoint).scheme
        correct_endpoint = correct_endpoint.replace(f"{scheme}://hub.", f"{scheme}://")
    if correct_endpoint.endswith('/'):
        correct_endpoint = correct_endpoint[:-1]
    return correct_endpoint


def get_xnet_endpoint(endpoint: str) -> str:
    # Use forward slash for URLs instead of os.path.join which uses backslash on Windows
    return f"{endpoint.rstrip('/')}/{XNET_API_PATH}"

def disable_xnet() -> bool:
    """Check if xnet is disabled.
    Returns:
        bool: True if xnet is disabled, False otherwise.
    """

    return os.getenv('CSGHUB_DISABLE_XNET', 'false').lower() == 'true'


def file_integrity_validation(file_path,
                              expected_sha256) -> None:
    """Validate the file hash is expected, if not, delete the file

    Args:
        file_path (str): The file to validate
        expected_sha256 (str): The expected sha256 hash

    Raises:
        FileIntegrityError: If file_path hash is not expected.

    """
    file_sha256 = compute_hash(file_path)
    if not file_sha256 == expected_sha256:
        os.remove(file_path)
        msg = 'File %s integrity check failed, the download may be incomplete, please try again.' % file_path
        raise FileIntegrityError(msg)


def compute_hash(file_path) -> str:
    BUFFER_SIZE = 1024 * 64  # 64k buffer size
    sha256_hash = hashlib.sha256()
    with open(file_path, 'rb') as f:
        while True:
            data = f.read(BUFFER_SIZE)
            if not data:
                break
            sha256_hash.update(data)
    return sha256_hash.hexdigest()


def pack_repo_file_info(
    repo_file_path: str, revision: str, *, commit_sha: Optional[str] = None
) -> Dict[str, str]:
    repo_file_info = {'Path': repo_file_path, 'Revision': revision}
    if commit_sha is not None:
        repo_file_info['CommitSHA'] = commit_sha
    return repo_file_info

def print_download_result(res):
    if isinstance(res, str):
        logger.info(res)
        return

    from huggingface_hub.utils import _format_size, tabulate
    from huggingface_hub.file_download import DryRunFileInfo
    
    if isinstance(res, DryRunFileInfo):
        res = [res]
    if isinstance(res, list) and (not res or isinstance(res[0], DryRunFileInfo)):
        total = sum(r.file_size for r in res if getattr(r, 'will_download', True))
        print(
            f"[dry-run] Will download {len([r for r in res if getattr(r, 'will_download', True)])} files (out of {len(res)}) totalling {_format_size(total)}.")
        columns = ["File", "Bytes to download"]
        items = []
        for info in sorted(res, key=lambda x: x.filename):
            items.append(
                [info.filename, _format_size(info.file_size) if getattr(info, 'will_download', True) else "-"])
        print(tabulate(items, headers=columns))

def check_repo_type(repo_type: str):
    if repo_type not in [REPO_TYPE_MODEL, REPO_TYPE_DATASET, REPO_TYPE_SPACE, REPO_TYPE_CODE, REPO_TYPE_MCPSERVER, REPO_TYPE_SKILL]:
        raise ValueError(f"invalid repo type, must be one of {REPO_TYPE_MODEL} or {REPO_TYPE_DATASET} or {REPO_TYPE_SPACE} or {REPO_TYPE_CODE} or {REPO_TYPE_MCPSERVER} or {REPO_TYPE_SKILL}")

def get_repo_url_prefix(repo_type: Optional[str] = None):
    if repo_type in [REPO_TYPE_DATASET, REPO_TYPE_SPACE, REPO_TYPE_CODE, REPO_TYPE_MCPSERVER, REPO_TYPE_SKILL]:
        return f"{repo_type}s"
    else:
        return f"{REPO_TYPE_MODEL}s"

def get_repo_git_prefix(repo_type: Optional[str] = None):
    if repo_type in [REPO_TYPE_DATASET, REPO_TYPE_SPACE, REPO_TYPE_CODE, REPO_TYPE_SKILL]:
        return f"{repo_type}s"
    elif repo_type in [REPO_TYPE_MCPSERVER]:
        return f"mcpservers"
    else:
        return f"{REPO_TYPE_MODEL}s"
