import os
import json
from typing import Optional
import subprocess
from typing import List, Optional, Union
from pathlib import Path
import requests
import base64
import shutil
import re
from urllib.parse import urlparse
from pycsghub.constants import (GIT_ATTRIBUTES_CONTENT, 
                                OPERATION_ACTION_GIT, 
                                REPO_TYPE_DATASET, 
                                REPO_TYPE_SPACE, 
                                REPO_TYPE_CODE)
from pycsghub.constants import (GIT_HIDDEN_DIR, GIT_ATTRIBUTES_FILE)
from pycsghub.utils import (build_csg_headers,
                            model_id_to_group_owner_name,
                            get_endpoint,
                            get_repo_url_prefix,
                            get_repo_git_prefix)
from pycsghub.repo_files import (CommitInfo,
                                 FileInfo,
                                 get_last_commit,
                                 list_repo_files,
                                 read_repo_file)
from pycsghub.upload_large_folder.path import filter_repo_objects
import logging

logger = logging.getLogger(__name__)

def ignore_folders(folder, contents):
    ignored = []
    exclude_list = [GIT_HIDDEN_DIR]
    for item in contents:
        if item in exclude_list:
            ignored.append(item)
    return ignored

class Repository:
    def __init__(
        self,
        repo_id: str,
        upload_path: str = "",
        path_in_repo: Optional[str] = "",
        branch_name: Optional[str] = "main",
        work_dir: Optional[str] = "/tmp/csg",
        user_name: Optional[str] = "",
        token: Optional[str] = "",
        license: Optional[str] = "apache-2.0",
        nickname: Optional[str] = "",
        description: Optional[str] = "",
        repo_type: Optional[str] = None,
        endpoint: Optional[str] = None,
        auto_create: Optional[bool] = True,
        sdk: Optional[str] = "",
        cluster_id: Optional[str] = "",
        resource_id: Optional[int] = 0,
        min_replica: Optional[int] = 0,
        env: Optional[dict] = {},
        template: Optional[str] = "",
        secrets: Optional[dict] = {},
        variables: Optional[str] = "",
        cover_image_url: Optional[str] = "",
        commit_message: Optional[str] = "commit files to CSGHub",
        delete_patterns: Optional[Union[str, List[str]]] = None,
        allow_patterns: Optional[Union[str, List[str]]] = None,
        ignore_patterns: Optional[Union[str, List[str]]] = None,
    ):
        self.repo_id = repo_id
        self.upload_path = upload_path
        self.path_in_repo = path_in_repo
        self.branch_name = branch_name
        self.work_dir = work_dir
        self.user_name = user_name
        self.token = token
        self.license = license
        self.nickname = nickname
        self.description = description
        self.repo_type = repo_type
        self.endpoint = endpoint
        self.auto_create = auto_create
        self.repo_url_prefix = self.get_url_prefix()
        self.namespace, self.name = model_id_to_group_owner_name(model_id=self.repo_id)
        self.repo_dir = os.path.join(self.work_dir, self.name)
        self.user_name = self.user_name if self.user_name else self.namespace
        self.sdk = sdk
        self.cluster_id = cluster_id
        self.resource_id = resource_id
        self.min_replica = min_replica
        self.env = env
        self.template = template
        self.secrets = secrets
        self.variables = variables
        self.cover_image_url = cover_image_url
        self.commit_message = commit_message or "commit files to CSGHub"
        self.delete_patterns = delete_patterns
        self.allow_patterns = allow_patterns
        self.ignore_patterns = ignore_patterns

    def get_url_prefix(self):
        return get_repo_url_prefix(repo_type=self.repo_type)

    def list_repo_files(
        self,
        revision: Optional[str] = None,
        path: Optional[str] = None,
    ) -> List[FileInfo]:
        return list_repo_files(
            self.repo_id,
            repo_type=self.repo_type,
            revision=revision or self.branch_name,
            path=path,
            endpoint=self.endpoint,
            token=self.token,
        )

    def read_repo_file(
        self,
        path_in_repo: str,
        revision: Optional[str] = None,
    ) -> bytes:
        return read_repo_file(
            self.repo_id,
            path_in_repo,
            repo_type=self.repo_type,
            revision=revision or self.branch_name,
            endpoint=self.endpoint,
            token=self.token,
        )

    def get_last_commit(self, revision: Optional[str] = None) -> CommitInfo:
        return get_last_commit(
            self.repo_id,
            repo_type=self.repo_type,
            revision=revision or self.branch_name,
            endpoint=self.endpoint,
            token=self.token,
        )
    
    def upload(self) -> None:
        if not os.path.exists(self.upload_path):
           raise ValueError("upload path does not exist")
       
        if not os.path.exists(self.work_dir):
            os.makedirs(self.work_dir, exist_ok=True)
        
        if self.auto_create:
            self.auto_create_repo_and_branch()
        
        if os.path.exists(self.repo_dir):
            shutil.rmtree(self.repo_dir)
            
        repo_url = self.generate_repo_clone_url()
        self.git_clone(branch_name=self.branch_name, repo_url=repo_url)
        
        git_cmd_workdir = self.copy_repo_files()
        self.apply_deletions(work_dir=git_cmd_workdir)
        
        self.track_large_files(work_dir=git_cmd_workdir)
        self.git_add(work_dir=git_cmd_workdir)
        self.git_commit(work_dir=git_cmd_workdir, commit_message=self.commit_message)
        number_of_commits = self.commits_to_push(work_dir=git_cmd_workdir)
        if number_of_commits > 1:
            self.git_push(work_dir=git_cmd_workdir)

    def copy_repo_files(self):
        from_path = ""
        git_cmd_workdir = ""
        
        from_path = self.upload_path
        git_cmd_workdir = self.repo_dir
        destination_path = git_cmd_workdir
        
        path_suffix = f"{self.path_in_repo.strip('/')}/" if self.path_in_repo else ""
        path_suffix = re.sub(r'^\./', '', path_suffix)
        
        destination_path = os.path.join(destination_path, path_suffix)
        
        if not os.path.exists(destination_path):
            os.makedirs(destination_path, exist_ok=True)
        
        if self.allow_patterns or self.ignore_patterns:
            self.remove_selected_files(destination_path)
        else:
            for item in os.listdir(destination_path):
                item_path = os.path.join(destination_path, item)
                if item != GIT_HIDDEN_DIR and item != GIT_ATTRIBUTES_FILE:
                    if os.path.isfile(item_path):
                        os.remove(item_path)
                    elif os.path.isdir(item_path):
                        shutil.rmtree(item_path)
                    
        if os.path.isfile(self.upload_path):
            shutil.copyfile(self.upload_path, destination_path)
        else:
            def ignore(folder, contents):
                ignored = ignore_folders(folder, contents)
                for item in contents:
                    path = os.path.join(folder, item)
                    if not os.path.isdir(path) and not self.is_selected(path, from_path):
                        ignored.append(item)
                return ignored

            shutil.copytree(from_path, destination_path, dirs_exist_ok=True, ignore=ignore)

        return git_cmd_workdir

    def is_selected(self, path: str, root: str) -> bool:
        relative_path = Path(os.path.relpath(path, root)).as_posix()
        return any(filter_repo_objects(
            [relative_path],
            allow_patterns=self.allow_patterns or None,
            ignore_patterns=self.ignore_patterns,
        ))

    def remove_selected_files(self, destination_path: str) -> None:
        # Files outside the patterns are not part of this upload, so keep them.
        for root, dirs, files in os.walk(destination_path):
            if GIT_HIDDEN_DIR in dirs:
                dirs.remove(GIT_HIDDEN_DIR)
            for name in files:
                path = os.path.join(root, name)
                if path == os.path.join(destination_path, GIT_ATTRIBUTES_FILE):
                    continue
                if self.is_selected(path, destination_path):
                    logger.debug(f"Replacing file {path} matched by the upload patterns.")
                    os.remove(path)

    def apply_deletions(self, work_dir: str) -> None:
        if not self.delete_patterns:
            return
        patterns = self.delete_patterns
        if isinstance(patterns, str):
            patterns = [patterns]
        base_dir = work_dir
        for pat in patterns:
            import glob
            for path in glob.glob(os.path.join(base_dir, pat), recursive=True):
                rel = os.path.relpath(path, base_dir)
                if os.path.isdir(path):
                    shutil.rmtree(path, ignore_errors=True)
                else:
                    try:
                        os.remove(path)
                    except OSError:
                        pass
                try:
                    self.run_subprocess("git rm -r --cached".split() + [rel], base_dir, check=False)
                except subprocess.CalledProcessError:
                    pass

    def auto_create_repo_and_branch(self):
        repoExist, branchExist = self.repo_exists()
        if not repoExist:
            response = self.create_new_repo()
            if response.status_code != 200:
                err_msg = f"fail to create new repo for {self.repo_id} with http status code '{response.status_code}' and message '{response.text}'"
                raise ValueError(err_msg)
            repoExist, branchExist = self.repo_exists()
        
        if not branchExist:
            response = self.create_new_branch()
            if response.status_code != 200:
                err_msg = f"fail to request new branch {self.branch_name} for {self.repo_id} with status code '{response.status_code}' and message {response.text}"
                raise ValueError(err_msg)
            branch_res = response.json()
            if branch_res["msg"] != "OK":
                raise ValueError(f"fail to create new branch {self.branch_name} for {self.repo_id}")

    def repo_exists(self):
        action_endpoint = get_endpoint(endpoint=self.endpoint)
        url = f"{action_endpoint}/api/v1/{self.repo_url_prefix}/{self.repo_id}/branches"
        headers = build_csg_headers(token=self.token, headers={
            "Content-Type": "application/json"
        })
        response = requests.get(url, headers=headers)
        if response.status_code != 200:
            return False, False
        
        response.raise_for_status()
        
        jsonRes = response.json()
        if jsonRes["msg"] != "OK":
            return True, False

        branches = jsonRes["data"]
        for b in branches:
            if b["name"] == self.branch_name:
                return True, True
        
        return True, False
        
    def create_new_branch(self):
        action_endpoint = get_endpoint(endpoint=self.endpoint)
        url = f"{action_endpoint}/api/v1/{self.repo_url_prefix}/{self.repo_id}/raw/.gitattributes"
        
        GIT_ATTRIBUTES_CONTENT_BASE64 = base64.b64encode(GIT_ATTRIBUTES_CONTENT.encode()).decode()

        data = {
            "message": f"create new branch {self.branch_name}",
            "new_branch": self.branch_name,
            "content": GIT_ATTRIBUTES_CONTENT_BASE64
        }
        
        headers = build_csg_headers(token=self.token, headers={
            "Content-Type": "application/json"
        })
        response = requests.post(url, json=data, headers=headers)
        if response.status_code != 200:
            logger.info(f"create branch on {url} response: {response.text}")
        response.raise_for_status()
        return response

    def create_new_repo(self):
        action_endpoint = get_endpoint(endpoint=self.endpoint)
        url = f"{action_endpoint}/api/v1/{self.repo_url_prefix}"

        data = {
            "namespace": self.namespace,
            "name": self.name,
            "nickname": self.nickname,
            "default_branch": "main",
            "private": True,
            "license": self.license,
            "description": self.description,
        }
        if self.repo_type == REPO_TYPE_SPACE:
            data["sdk"] = self.sdk
            data["cluster_id"] = self.cluster_id
            data["resource_id"] = self.resource_id
            data["min_replica"] = self.min_replica
            data["env"] = json.dumps(self.env) if self.env else ""
            data["template"] = self.template
            data["secrets"] = json.dumps(self.secrets) if self.secrets else ""
            data["variables"] = self.variables
            data["cover_image_url"] = self.cover_image_url

        headers = build_csg_headers(token=self.token, headers={
            "Content-Type": "application/json"
        })
        response = requests.post(url, json=data, headers=headers)
        exist_msg = "duplicate key value violates unique constraint"
        if response.status_code != 200 and exist_msg not in response.text :
            logger.error(f"create repo on {url} response: {response.text}")
        response.raise_for_status()
        return response

    def generate_repo_clone_url(self) -> str:
        clone_endpoint = get_endpoint(endpoint=self.endpoint, operation=OPERATION_ACTION_GIT)
        clone_url = f"{clone_endpoint}/{get_repo_git_prefix(repo_type=self.repo_type)}/{self.repo_id}.git"
        scheme = urlparse(clone_url).scheme
        clone_url = clone_url.replace(f"{scheme}://", f"{scheme}://{self.user_name}:{self.token}@")
        logger.debug(f"generate clone url: {clone_url} on branch {self.branch_name}")
        return clone_url

    def git_clone(
        self, 
        branch_name: str, 
        repo_url: str
    ) -> subprocess.CompletedProcess:
        try:
            env = os.environ.copy()
            env.update({"GIT_LFS_SKIP_SMUDGE": "1"})
            result = self.run_subprocess(
                command=f"git clone -b {branch_name} {repo_url}", 
                folder=self.work_dir,
                check=True,
                env=env
            ).stdout.strip()
        except subprocess.CalledProcessError as exc:
            raise EnvironmentError(exc.stderr)
        return result
    
    def git_add(
        self, 
        work_dir: str, 
        pattern: str = "."
    ) -> subprocess.CompletedProcess:
        try:
            result = self.run_subprocess("git add -v".split() + [pattern], work_dir)
        except subprocess.CalledProcessError as exc:
            raise EnvironmentError(exc.stderr)
        return result

    def git_commit(
        self,
        work_dir: str,
        commit_message: str = "commit files to CSGHub",
    ) -> Optional[subprocess.CompletedProcess]:
        staged = self.run_subprocess(["git", "diff", "--cached", "--quiet"], work_dir, check=False)
        if staged.returncode == 0:
            logger.info("No staged changes to commit in %s; skipping git commit.", work_dir)
            return None
        if staged.returncode != 1:
            raise EnvironmentError(staged.stderr or staged.stdout)
        try:
            result = self.run_subprocess("git commit -v -m".split() + [commit_message], work_dir)
        except subprocess.CalledProcessError as exc:
            if len(exc.stderr) > 0:
                raise EnvironmentError(exc.stderr)
            else:
                raise EnvironmentError(exc.stdout)
        return result

    def git_push(
        self,
        work_dir: str,
    ) -> subprocess.CompletedProcess:
        try:
            result = self.run_subprocess("git push".split(), work_dir)
        except subprocess.CalledProcessError as exc:
            if len(exc.stderr) > 0:
                raise EnvironmentError(exc.stderr)
            else:
                raise EnvironmentError(exc.stdout)
        return result
    
    def commits_to_push(self, work_dir: Union[str, Path]) -> int:
        try:
            result = self.run_subprocess(f"git cherry -v", work_dir)
            return len(result.stdout.split("\n"))
        except subprocess.CalledProcessError as exc:
            raise EnvironmentError(exc.stderr)

    def track_large_files(self, work_dir: str, pattern: str = ".") -> List[str]:
        files_to_be_tracked_with_lfs = []

        deleted_files = self.list_deleted_files(work_dir=work_dir)

        for filename in self.list_files_to_be_staged(work_dir=work_dir, pattern=pattern):
            if filename in deleted_files:
                continue
            
            logger.debug(f"Checking file {filename} for LFS tracking.")
            path_to_file = os.path.join(os.getcwd(), work_dir, filename)
            size_in_mb = os.path.getsize(path_to_file) / (1024 * 1024)

            if size_in_mb >= 1 and not self.is_tracked_with_lfs(filename=path_to_file) and not self.is_git_ignored(filename=path_to_file):
                self.lfs_track(work_dir=work_dir,patterns=filename,filename=True)
                files_to_be_tracked_with_lfs.append(filename)

        self.lfs_untrack(work_dir=work_dir, patterns=deleted_files)

        return files_to_be_tracked_with_lfs

    def set_git_config_quotepath(self, work_dir: str) -> None:
        try:
            self.run_subprocess("git config --global core.quotepath false".split(), work_dir)
        except subprocess.CalledProcessError:
            try:
                self.run_subprocess("git config core.quotepath false".split(), work_dir)
            except subprocess.CalledProcessError:
                pass

    def list_files_to_be_staged(self, work_dir: str, pattern: str = ".") -> List[str]:
        try:
            self.set_git_config_quotepath(work_dir)
            p = self.run_subprocess("git ls-files --exclude-standard -mo".split() + [pattern], work_dir)
            output = p.stdout.strip()
            if len(output):
                logger.debug(f"Files to be staged: {output}")
                files = output.split("\n")
            else:
                files = []
        except subprocess.CalledProcessError as exc:
            raise EnvironmentError(exc.stderr)

        return files
    
    def list_deleted_files(self, work_dir: str) -> List[str]:
        try:
            # -z keeps paths unquoted, so names with spaces come through intact
            git_status = self.run_subprocess("git status -s -z".split(), work_dir).stdout
        except subprocess.CalledProcessError as exc:
            raise EnvironmentError(exc.stderr)

        deleted_files = []
        entries = iter(git_status.split("\0"))
        for entry in entries:
            if not entry:
                continue
            status, path = entry[:2], entry[3:]
            if "R" in status or "C" in status:
                next(entries)  # renames and copies are followed by the source path
            if "D" in status:
                deleted_files.append(path)
        return deleted_files

    def lfs_track(self, work_dir: str, patterns: Union[str, List[str]], filename: bool = False):
        if isinstance(patterns, str):
            patterns = [patterns]
        try:
            for pattern in patterns:
                options = ["--filename"] if filename else []
                self.run_subprocess(["git", "lfs", "track", *options, pattern], work_dir)
        except subprocess.CalledProcessError as exc:
            raise EnvironmentError(exc.stderr)


    def lfs_untrack(self, work_dir: str, patterns: Union[str, List[str]]):
        if isinstance(patterns, str):
            patterns = [patterns]
        try:
            for pattern in patterns:
                self.run_subprocess("git lfs untrack".split() + [pattern], work_dir)
        except subprocess.CalledProcessError as exc:
            raise EnvironmentError(exc.stderr)

    def is_tracked_with_lfs(self, filename: Union[str, Path]) -> bool:
        folder = Path(filename).parent
        filename = Path(filename).name

        try:
            p = self.run_subprocess("git check-attr -a".split() + [filename], folder)
            attributes = p.stdout.strip()
        except subprocess.CalledProcessError as exc:
            raise OSError(exc.stderr)

        if len(attributes) == 0:
            return False

        found_lfs_tag = {"diff": False, "merge": False, "filter": False}

        for attribute in attributes.split("\n"):
            for tag in found_lfs_tag.keys():
                if tag in attribute and "lfs" in attribute:
                    found_lfs_tag[tag] = True

        return all(found_lfs_tag.values())

    def is_git_ignored(self, filename: Union[str, Path]) -> bool:
        folder = Path(filename).parent
        filename = Path(filename).name

        try:
            p = self.run_subprocess("git check-ignore".split() + [filename], folder, check=False)
            is_ignored = not bool(p.returncode)
        except subprocess.CalledProcessError as exc:
            raise OSError(exc.stderr)

        return is_ignored

    def run_subprocess(
        self,
        command: Union[str, List[str]],
        folder: Optional[Union[str, Path]] = None,
        check: bool = True,
        **kwargs,
        ) -> subprocess.CompletedProcess:
        if isinstance(command, str):
            command = command.split()

        if isinstance(folder, Path):
            folder = str(folder)

        return subprocess.run(
            command,
            stderr=subprocess.PIPE,
            stdout=subprocess.PIPE,
            check=check,
            encoding="utf-8",
            errors="replace",
            cwd=folder or os.getcwd(),
            **kwargs,
        )   
