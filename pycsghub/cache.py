import hashlib
import json
import logging
import os
import re
import tempfile
from shutil import move, rmtree
from typing import Dict, Union

logger = logging.getLogger(__name__)

_COMMIT_HASH_PATTERN = re.compile(r'[0-9a-f]{7,64}')


def is_same_revision(cached_revision: str, revision: str) -> bool:
    """Check whether two revisions refer to the same cached content.

    Branch and tag names must match exactly. Only commit hashes may be abbreviated.
    """
    if cached_revision == revision:
        return True
    if not (_COMMIT_HASH_PATTERN.fullmatch(cached_revision) and _COMMIT_HASH_PATTERN.fullmatch(revision)):
        return False
    return cached_revision.startswith(revision) or revision.startswith(cached_revision)


class FileSystemCache(object):
    KEY_FILE_NAME = '.msc'
    MODEL_META_FILE_NAME = '.mdl'
    MODEL_META_MODEL_ID = 'id'
    MODEL_VERSION_FILE_NAME = '.mv'
    """Local file cache.
    """

    def __init__(
        self,
        cache_root_location: str,
        **kwargs,
    ):
        """Base file system cache interface.

        Args:
            cache_root_location (str): The root location to store files.
            kwargs(dict): The keyword arguments.
        """
        os.makedirs(cache_root_location, exist_ok=True)
        self.cache_root_location = cache_root_location
        self.load_cache()

    def get_root_location(self):
        return self.cache_root_location

    def load_cache(self):
        self.cached_files = []
        cache_keys_file_path = os.path.join(self.cache_root_location,
                                            FileSystemCache.KEY_FILE_NAME)
        if os.path.exists(cache_keys_file_path):
            try:
                with open(cache_keys_file_path, 'r', encoding='utf-8') as f:
                    self.cached_files = json.load(f)
            except (json.JSONDecodeError, UnicodeDecodeError):
                logger.warning(
                    "Failed to load cache file %s, it may be in an old format. "
                    "Resetting cache index.", cache_keys_file_path)
                self.cached_files = []

    def save_cached_files(self):
        """Save cache metadata."""
        cache_keys_file_path = os.path.join(self.cache_root_location,
                                            FileSystemCache.KEY_FILE_NAME)
        fd, fn = tempfile.mkstemp()
        with open(fd, 'w', encoding='utf-8') as f:
            json.dump(self.cached_files, f, ensure_ascii=False)
        move(fn, cache_keys_file_path)

    def get_file(self, key):
        """Check the key is in the cache, if exist, return the file, otherwise return None.

        Args:
            key(str): The cache key.

        Raises:
            None
        """
        pass

    def put_file(self, key, location):
        """Put file to the cache.

        Args:
            key (str): The cache key
            location (str): Location of the file, we will move the file to cache.

        Raises:
            None
        """
        pass

    def remove_key(self, key):
        """Remove cache key in index, The file is removed manually

        Args:
            key (dict): The cache key.
        """
        if key in self.cached_files:
            self.cached_files.remove(key)
            self.save_cached_files()

    def exists(self, key):
        for cache_file in self.cached_files:
            if cache_file == key:
                return True

        return False

    def clear_cache(self):
        """Remove all files and metadata from the cache
        In the case of multiple cache locations, this clears only the last one,
        which is assumed to be the read/write one.
        """
        rmtree(self.cache_root_location)
        self.load_cache()

    def hash_name(self, key):
        return hashlib.sha256(key.encode()).hexdigest()


class ModelFileSystemCache(FileSystemCache):
    """Local cache file layout
       cache_root/owner/model_name/individual cached files and cache index file '.mcs'
       Save only one version for each file.
    """

    def __init__(self, cache_root, owner=None, name=None, local_dir: Union[str, None] = None):
        """Put file to the cache
        Args:
            cache_root(`str`): The csghub local cache root(default: ~/.cache/csghub/)
            owner(`str`): The model owner.
            name('str'): The name of the model
        Returns:
        Raises:
            None
        <Tip>
            model_id = {owner}/{name}
        </Tip>
        """
        if owner is None or name is None:
            # get model meta from
            super().__init__(os.path.join(cache_root))
            self.load_model_meta()
        else:
            super().__init__(os.path.join(cache_root, owner, name))
            self.model_meta = {
                FileSystemCache.MODEL_META_MODEL_ID: '%s/%s' % (owner, name)
            }
            self.save_model_meta()
        self.cached_model_revision = self.load_model_version()
        self.local_dir = local_dir

    def get_root_location(self):
        if self.local_dir is not None:
            return self.local_dir
        else:
            return self.cache_root_location

    def _get_local_dir_key(self):
        root = self.get_root_location()
        if getattr(self, '_cached_local_dir_root', None) != root:
            self._cached_local_dir_root = root
            self._cached_local_dir_key = os.path.normcase(os.path.realpath(root))
        return self._cached_local_dir_key

    def get_cached_files(self, *, include_legacy: bool = True):
        target = self._get_local_dir_key()
        scoped = [
            entry for entry in self.cached_files
            if entry.get('LocalDir') == target
        ]
        if not include_legacy:
            return scoped
        scoped_paths = {entry['Path'] for entry in scoped}
        legacy = [
            entry for entry in self.cached_files
            if 'LocalDir' not in entry and entry['Path'] not in scoped_paths
        ]
        return scoped + legacy

    def load_model_meta(self):
        meta_file_path = os.path.join(self.cache_root_location,
                                      FileSystemCache.MODEL_META_FILE_NAME)
        if os.path.exists(meta_file_path):
            try:
                with open(meta_file_path, 'r', encoding='utf-8') as f:
                    self.model_meta = json.load(f)
            except (json.JSONDecodeError, UnicodeDecodeError):
                logger.warning(
                    "Failed to load model meta file %s, it may be in an old format. "
                    "Resetting model meta.", meta_file_path)
                self.model_meta = {FileSystemCache.MODEL_META_MODEL_ID: 'unknown'}
        else:
            self.model_meta = {FileSystemCache.MODEL_META_MODEL_ID: 'unknown'}

    def load_model_version(self):
        model_version_file_path = os.path.join(
            self.cache_root_location, FileSystemCache.MODEL_VERSION_FILE_NAME)
        if os.path.exists(model_version_file_path):
            with open(model_version_file_path, 'r') as f:
                return f.read().strip()
        else:
            return None

    def save_model_version(self, revision_info: Dict):
        model_version_file_path = os.path.join(
            self.cache_root_location, FileSystemCache.MODEL_VERSION_FILE_NAME)
        with open(model_version_file_path, 'w') as f:
            version_info_str = 'Revision:%s' % (
                revision_info['Revision'])
            f.write(version_info_str)

    def get_model_id(self):
        return self.model_meta[FileSystemCache.MODEL_META_MODEL_ID]

    def save_model_meta(self):
        meta_file_path = os.path.join(self.cache_root_location,
                                      FileSystemCache.MODEL_META_FILE_NAME)
        with open(meta_file_path, 'w', encoding='utf-8') as f:
            json.dump(self.model_meta, f, ensure_ascii=False)

    def get_file_by_path(self, file_path):
        """Retrieve the cache if there is file match the path.

        Args:
            file_path (str): The file path in the model.

        Returns:
            path: the full path of the file.
        """
        for cached_file in self.get_cached_files():
            if file_path == cached_file['Path']:
                cached_file_path = os.path.join(self.get_root_location(),
                                                cached_file['Path'])
                if os.path.exists(cached_file_path):
                    return cached_file_path
                elif 'LocalDir' in cached_file:
                    self.remove_key(cached_file)

        return None

    def get_file_by_path_and_commit_id(self, file_path, commit_id):
        """Retrieve the cache if there is file match the path.

        Args:
            file_path (str): The file path in the model.
            commit_id (str): The commit id of the file

        Returns:
            path: the full path of the file.
        """
        for cached_file in self.get_cached_files():
            if file_path == cached_file['Path'] and \
               is_same_revision(cached_file['Revision'], commit_id):
                cached_file_path = os.path.join(self.get_root_location(),
                                                cached_file['Path'])
                if os.path.exists(cached_file_path):
                    return cached_file_path
                elif 'LocalDir' in cached_file:
                    self.remove_key(cached_file)

        return None

    def get_file_by_info(self, model_file_info):
        """Check if exist cache file.

        Args:
            model_file_info (ModelFileInfo): The file information of the file.

        Returns:
            str: The file path.
        """
        cache_key = self.__get_cache_key(model_file_info)
        for cached_file in self.get_cached_files():
            if all(cached_file.get(field) == value for field, value in cache_key.items()):
                orig_path = os.path.join(self.get_root_location(),
                                         cached_file['Path'])
                if os.path.exists(orig_path):
                    return orig_path
                else:
                    self.remove_key(cached_file)
                    break

        return None

    def __get_cache_key(self, model_file_info):
        cache_key = {
            'Path': model_file_info['Path'],
            'Revision': model_file_info['Revision'],
            'LocalDir': self._get_local_dir_key(),
        }
        if 'CommitSHA' in model_file_info:
            cache_key['CommitSHA'] = model_file_info['CommitSHA']
        return cache_key

    @staticmethod
    def __matches_cache_key(cached_key, requested_key):
        return (
            cached_key['Path'] == requested_key['Path']
            and is_same_revision(cached_key['Revision'], requested_key['Revision'])
            and (
                'CommitSHA' not in requested_key
                or cached_key.get('CommitSHA') == requested_key['CommitSHA']
            )
        )

    def exists(self, model_file_info):
        """Check the file is cached or not.

        Args:
            model_file_info (CachedFileInfo): The cached file info

        Returns:
            bool: If exists return True otherwise False
        """
        key = self.__get_cache_key(model_file_info)
        file_path = os.path.join(self.get_root_location(), key['Path'])
        # Online checks include CommitSHA; ignore legacy unscoped entries so
        # upgraded caches revalidate and record LocalDir before trusting them.
        allow_legacy = 'CommitSHA' not in key
        for cached_key in self.get_cached_files(include_legacy=allow_legacy):
            if self.__matches_cache_key(cached_key, key):
                if os.path.exists(file_path):
                    return True
                if 'LocalDir' in cached_key:
                    self.remove_key(cached_key)
                break
        return False

    def remove_if_exists(self, model_file_info):
        """We in cache, remove it.

        Args:
            model_file_info (ModelFileInfo): The model file information from server.
        """
        target = self._get_local_dir_key()
        for cached_file in self.cached_files:
            if (
                cached_file['Path'] == model_file_info['Path']
                and cached_file.get('LocalDir') == target
            ):
                self.remove_key(cached_file)
                file_path = os.path.join(self.cache_root_location, cached_file['Path'])
                if self.local_dir is not None:
                    file_path = os.path.join(self.local_dir, cached_file['Path'])
                if os.path.exists(file_path):
                    os.remove(file_path)
                break

    def put_file(self, model_file_info, model_file_location):
        """Put model on model_file_location to cache, the model first download to /tmp, and move to cache.

        Args:
            model_file_info (str): The file description returned by get_model_files.
            model_file_location (str): The location of the temporary file.

        Returns:
            str: The location of the cached file.
        """
        self.remove_if_exists(model_file_info)
        cache_key = self.__get_cache_key(model_file_info)
        cache_full_path = os.path.join(self.cache_root_location, cache_key['Path'])
        if self.local_dir is not None:
            cache_full_path = os.path.join(self.local_dir, cache_key['Path'])
        cache_file_dir = os.path.dirname(cache_full_path)
        if not os.path.exists(cache_file_dir):
            os.makedirs(cache_file_dir, exist_ok=True)
        if os.path.exists(cache_full_path):
            os.remove(cache_full_path)
        # We can't make operation transaction
        move(model_file_location, cache_full_path)
        # Drop any legacy (unscoped) index entries for the same Path once a
        # LocalDir-scoped entry is written, so they do not linger and leak
        # into other local_dir queries.
        self.cached_files = [
            entry for entry in self.cached_files
            if not ('LocalDir' not in entry and entry.get('Path') == cache_key['Path'])
        ]
        self.cached_files.append(cache_key)
        self.save_cached_files()
        return cache_full_path
