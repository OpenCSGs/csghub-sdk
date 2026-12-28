## Use cases of command line

```shell
# set env token on linux 
export CSGHUB_TOKEN=your_access_token

# set env token on window command
set CSGHUB_TOKEN=your_access_token

# set env token on window powershell
$env:CSGHUB_TOKEN="your_access_token"
```

### Example works for Linux and Window CMD

```shell
# download model
csghub-cli download OpenCSG/csg-wukong-1B

# download single file
csghub-cli download OpenCSG/csg-wukong-1B config.json

# preview a download (also works without a filename)
csghub-cli download OpenCSG/csg-wukong-1B config.json --dry-run

# download model with allow patterns '*.json' and ignore '*_config.json' pattern of files
csghub-cli download OpenCSG/csg-wukong-1B --allow-patterns "*.json" --ignore-patterns "tokenizer.json"

# download model with ignore patterns '*.json' and '*.bin' pattern of files to /Users/hhwang/temp/wukong
csghub-cli download OpenCSG/csg-wukong-1B --allow-patterns "*.json" --ignore-patterns "tokenizer.json" --local-dir /Users/hhwang/temp/wukong

# download dataset
csghub-cli download OpenCSG/GitLab-DataSets-V1 -t dataset

# download space
csghub-cli download OpenCSG/csg-wukong-1B -t space

# upload local large folder '/Users/hhwang/temp/abc' to model repo 'wanghh2000/model05'
csghub-cli upload-large-folder wanghh2000/model05 /Users/hhwang/temp/abc

# list inference instances for user 'wanghh2000'
csghub-cli inference list -u wanghh2000

# start inference instance for model repo 'wanghh2000/Qwen2.5-0.5B-Instruct' with ID '1358'
csghub-cli inference start wanghh2000/Qwen2.5-0.5B-Instruct 1358

# stop inference instance for model repo 'wanghh2000/Qwen2.5-0.5B-Instruct' with ID '1358'
csghub-cli inference stop wanghh2000/Qwen2.5-0.5B-Instruct 1358

# list fine-tuning instances for user 'wanghh2000'
csghub-cli finetune list -u wanghh2000

# start fine-tuning instance for model repo 'OpenCSG/csg-wukong-1B' with ID '326'
csghub-cli finetune start OpenCSG/csg-wukong-1B 326

# stop fine-tuning instance for model repo 'OpenCSG/csg-wukong-1B' with ID '326'
csghub-cli finetune stop OpenCSG/csg-wukong-1B 326

# upload a single file to folder1
csghub-cli upload wanghh2000/myprivate1 abc/3.txt folder1

# upload local folder '/Users/hhwang/temp/jsonl' to root path of repo 'wanghh2000/m01' with default branch
csghub-cli upload wanghh2000/m01 /Users/hhwang/temp/jsonl

# upload local folder '/Users/hhwang/temp/jsonl' to root path of repo 'wanghh2000/m04' with token 'xxxxxx' and v2 branch
csghub-cli upload wanghh2000/m04 /Users/hhwang/temp/jsonl -k xxxxxx --revision v2

# upload local folder '/Users/hhwang/temp/jsonl' to path 'test/files' of repo 'wanghh2000/m01' with branch v1
csghub-cli upload wanghh2000/m01 /Users/hhwang/temp/jsonl test/files --revision v1

# upload local folder '/Users/hhwang/temp/jsonl' to path 'test/files' of repo 'wanghh2000/m01' with token 'xxxxxx'
csghub-cli upload wanghh2000/m01 /Users/hhwang/temp/jsonl test/files -k xxxxxx

# auto upload large file in multi-part mode by 'git push' under working directory
csghub-cli lfs-enable-largefiles ./

# print csghub-cli version
csghub-cli version

# print csghub-cli environment for debug or report issue with `csghub-cli env`
csghub-cli env

# show the account that the current token belongs to
csghub-cli whoami

# list personal access tokens (secrets are masked)
csghub-cli tokens list

# create a token; copy the printed secret immediately because it is shown only once
csghub-cli tokens create ci-upload --expires-at 2027-01-01T00:00:00Z

# rename a token, or change / clear its expiration
csghub-cli tokens update 12 --name ci-upload-renamed
csghub-cli tokens update 12 --expires-at 2028-01-01T00:00:00Z
csghub-cli tokens update 12 --clear-expiration

# disable, enable, rotate, or revoke a token
csghub-cli tokens disable 12
csghub-cli tokens enable 12
csghub-cli tokens refresh 12
csghub-cli tokens revoke 12

# every account subcommand supports --help and accepts -k/--token plus -e/--endpoint
csghub-cli tokens create --help

# list repository files without downloading the repo; prints path and size when available
csghub-cli ls OpenCSG/csg-wukong-1B

# list a subdirectory on a specific revision, or print JSON output
csghub-cli ls OpenCSG/csg-wukong-1B -r main --path configs
csghub-cli ls OpenCSG/csg-wukong-1B --json

# dataset tree/file endpoints require a token
csghub-cli ls OpenCSG/GitLab-DataSets-V1 -t dataset -k YOUR_TOKEN

# print a repository file to stdout (raw bytes; safe to redirect)
csghub-cli cat OpenCSG/csg-wukong-1B config.json
csghub-cli cat OpenCSG/GitLab-DataSets-V1 data/file.jsonl -t dataset -k YOUR_TOKEN > file.jsonl
```

### Example for Window Powershell

Due to differences in parameter parsing, please refer to the following commands when using Windows PowerShell.

```
# download model
csghub-cli download wanghh2000/MyMind-0.05B

# download model with allow patterns '*.json' and ignore '*_config.json' pattern of files
csghub-cli download wanghh2000/MyMind-0.05B --allow-patterns="*.json" --ignore-patterns="*_config.json"

# download dataset
csghub-cli download wanghh2000/data-refine2 -t dataset
```

Notes: 
- `csghub-cli ls` and `csghub-cli cat` browse repository files without downloading the full snapshot. Both accept `-t` / `--repo-type`, `-r` / `--revision`, `-e` / `--endpoint` and `-k` / `--token`; `ls` also accepts `--path` and `--json`. `cat` writes raw bytes to stdout (binary safe) and prints errors to stderr with exit code 1. Dataset `ls`/`cat` calls require a valid token because the server's dataset tree and file-content (`resolve`) endpoints require login.
- `csghub-cli whoami` and the `csghub-cli tokens` subcommands use the same token resolution as the rest of the CLI (`-k` / `--token`, then `CSGHUB_TOKEN`, then the token file). Token operations resolve the account name with `whoami()` unless `-u` / `--username` is provided.
- `csghub-cli tokens create` and `csghub-cli tokens refresh` print the full secret to stdout exactly once; save it immediately. `revoke` is an alias of `delete`.
- `csghub-cli upload` will create repo and its branch if they do not exist. The default branch is `main`. If you want to upload to a specific branch, you can use the `--revision` option. If the branch does not exist, it will be created. If the branch already exists, the files will be uploaded to that branch. 
- `csghub-cli upload` has a limitation of the file size to 4GB. If you need to upload larger files, you can use the `csghub-cli upload-large-folder` command.

When using the `upload-large-folder` command to upload a folder, the upload progress will be recorded in the `.cache` folder within the upload directory to support resumable uploads. Do not delete the `.cache` folder before the upload is complete.

If a multipart upload expires on the server or its parts are lost, completing the upload will keep failing. After 10 consecutive completion failures, or immediately when the server rejects the request with a 4xx response, the SDK clears the cached part list for that file and re-uploads it from scratch.

Download location is `~/.cache/csg/` by default.
