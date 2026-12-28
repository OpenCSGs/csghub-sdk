## SDK使用示例

### 模型下载

```python
from pycsghub.snapshot_download import snapshot_download
token = "your_access_token"

endpoint = "https://hub.opencsg.com"
repo_type = "model"
repo_id = 'OpenCSG/csg-wukong-1B'
cache_dir = '/Users/hhwang/temp/'
result = snapshot_download(repo_id, repo_type=repo_type, cache_dir=cache_dir, endpoint=endpoint, token=token,)
```

### 模型下载时允许'*.json'模式的文件并忽略'*_config.json'模式的文件

```python
from pycsghub.snapshot_download import snapshot_download
token = "your_access_token"

endpoint = "https://hub.opencsg.com"
repo_id = 'OpenCSG/csg-wukong-1B'
cache_dir = '/Users/hhwang/temp/'
allow_patterns = ["*.json"]
ignore_patterns = ["*_config.json"]
result = snapshot_download(repo_id, cache_dir=cache_dir, endpoint=endpoint, token=token, allow_patterns=allow_patterns, ignore_patterns=ignore_patterns)
```

### 数据集下载
```python
from pycsghub.snapshot_download import snapshot_download
token = "your_access_token"

endpoint = "https://hub.opencsg.com"
repo_id = 'AIWizards/tmmluplus'
repo_type = "dataset"
cache_dir = '/Users/xiangzhen/Downloads/'
result = snapshot_download(repo_id, repo_type=repo_type, cache_dir=cache_dir, endpoint=endpoint, token=token)
```

### 单文件下载

使用`file_download`封装接口进行单文件下载

```python
from pycsghub.file_download import file_download
token = "your_access_token"

endpoint = "https://hub.opencsg.com"
repo_type = "model"
repo_id = 'OpenCSG/csg-wukong-1B'
cache_dir = '/home/test/'
result = file_download(repo_id, file_name='README.md', cache_dir=cache_dir, endpoint=endpoint, token=token, repo_type=repo_type)
```

使用`http_get`接口进行单文件下载

```python
from pycsghub.file_download import http_get
token = "your_access_token"

url = "https://hub.opencsg.com/api/v1/models/OpenCSG/csg-wukong-1B/resolve/tokenizer.model"
local_dir = '/home/test/'
file_name = 'test.txt'
headers = None
cookies = None
http_get(url=url, token=token, local_dir=local_dir, file_name=file_name, headers=headers, cookies=cookies)
```

### 单文件上传

```python
from pycsghub.file_upload import http_upload_file

token = "your_access_token"

endpoint = "https://hub.opencsg.com"
repo_type = "model"
repo_id = 'wanghh2000/myprivate1'
result = http_upload_file(repo_id, endpoint=endpoint, token=token, repo_type='model', file_path='test1.txt')
```

### 多文件上传

```python
from pycsghub.file_upload import http_upload_file

token = "your_access_token"

endpoint = "https://hub.opencsg.com"
repo_type = "model"
repo_id = 'wanghh2000/myprivate1'

repo_files = ["1.txt", "2.txt"]
for item in repo_files:
    http_upload_file(repo_id=repo_id, repo_type=repo_type, file_path=item, endpoint=endpoint, token=token)
```

### 上传本地目录到仓库

在开始之前，请确保您已安装 Git-LFS（安装说明请参见 [这里](https://git-lfs.github.com/)）。

```python
from pycsghub.repository import Repository

token = "your access token"

r = Repository(
    repo_id="wanghh2003/ds15",
    upload_path="/Users/hhwang/temp/bbb/jsonl",
    user_name="wanghh2003",
    token=token,
    repo_type="dataset",
)

r.upload()
```

### 上传本地目录到仓库的指定目录

在开始之前，请确保您已安装 Git-LFS（安装说明请参见 [这里](https://git-lfs.github.com/)）。

```python
from pycsghub.repository import Repository

token = "your access token"

r = Repository(
    repo_id="wanghh2000/model01",
    upload_path="/Users/hhwang/temp/jsonl",
    path_in_repo="test/abc",
    user_name="wanghh2000",
    token=token,
    repo_type="model",
    branch_name="v1",
)

r.upload()
```

### 兼容huggingface的模型加载

huggingface的transformers库支持直接输入huggingface上的repo_id以下载并读取相关模型，如下列所示：

```
from transformers import AutoModelForCausalLM
model = AutoModelForCausalLM.from_pretrained('model/repoid')
```

在这段代码中，hf的transformer库首先下载模型到本地cache文件夹中，然后读取配置，并通过反射到相关类进行加载的方式加载模型。

CSGHub SDK v0.2版本为了兼容huggingface也提供用户最常用的功能，模型下载与加载。并可以通过如下的方式进行模型下载与加载

```python
# 注意首先要进行环境变量设置，因为下载需要token，下述api的调用，会直接在环境变量中查找相应的token。
# import os 
# os.environ['CSGHUB_TOKEN'] = 'your_access_token'
from pycsghub.repo_reader import AutoModelForCausalLM
model = AutoModelForCausalLM.from_pretrained('model/repoid')
```

这段代码首先：

1. 调用CSGHub SDK库的`snapshot_download`下载相关文件。

2. 通过动态批量类生成与类名反射机制，批量创建大量与transformers自动类加载的重名类。

3. 为其赋予from_pretrained方法，这样读取出来的模型即为hf-transformers模型。

### 沙箱（异步 HTTP 客户端）

SDK 提供 `pycsghub.sandbox_client`，用于 CSGHub 沙箱生命周期与运行时接口（异步）。默认 `base_url` 与公网 Hub 一致（`https://hub.opencsg.com`，见 `DEFAULT_CSGHUB_DOMAIN`）。若使用自建 Hub 或独立 AI 网关，请配置 `CsgHubSandboxConfig`；`aigateway_url` 为空时，运行时请求与 `base_url` 同源。

鉴权与全库一致：可在 `CsgHubSandbox(token=...)` 传入 token，否则使用 `CSGHUB_TOKEN` 或 token 文件（`get_token_to_send`）。一般 HTTP 错误抛出 `SandboxHttpError` 或 `SandboxTransportError`；`stream_execute_command` 在失败时 **仅 yield** `ERROR: ...` 行，不抛异常。

```python
import asyncio
from pycsghub.sandbox_client import CsgHubSandbox, SandboxCreateRequest

async def main() -> None:
    client = CsgHubSandbox(token="your_access_token")
    spec = SandboxCreateRequest(
        image="your-runner-image:tag",
        resource_id=77,
        sandbox_name="my-sandbox",
    )
    resp = await client.create_sandbox(spec)
    print(resp.spec.sandbox_name, resp.state.status)

asyncio.run(main())
```

### 沙箱（命令行）

安装本包后，可使用 `csghub-cli sandbox` 子命令组，包含 `create`、`get`、`start`、`stop`、`delete`（与 `stop` 语义相同）、`exec`、`upload`、`health`。公共参数：`-e` / `--endpoint`（Hub 的 `base_url`，默认 `https://hub.opencsg.com`）、`--aigateway-url`（运行时走独立 AI 网关时填写）、`-k` / `--token`（可选；不传则与全库一致使用 `CSGHUB_TOKEN` 或 token 文件）。

示例：

```bash
csghub-cli sandbox create -i your-runner-image:tag -n my-sandbox -k YOUR_TOKEN
csghub-cli sandbox get my-sandbox -k YOUR_TOKEN
csghub-cli sandbox exec my-sandbox "echo hello" -k YOUR_TOKEN
csghub-cli sandbox upload my-sandbox ./local-file.txt -k YOUR_TOKEN
csghub-cli sandbox health my-sandbox -k YOUR_TOKEN
```

若需完整 `SandboxCreateRequest` JSON，可使用 `--spec path/to/spec.json` 代替 `--image` / `--name`（`--spec` 优先，传入后会忽略 `--image` / `--name`）。生命周期类命令输出 JSON；`exec` 将流式输出逐行打印到标准输出（任一行以 `ERROR:` 开头则进程退出码为 1）；`upload` 输出 JSON 响应消息；`health` 成功时打印 `ok`。

### 账号自检与个人访问令牌管理

`pycsghub.account`（也可直接从 `pycsghub` 导入）提供 token 对应账号自检，以及个人访问令牌的完整增删改查、启用/禁用与刷新。令牌操作的 `username` 可选：不传时会先调用 `whoami()` 自动解析。token 无效、过期或缺失时抛出 `pycsghub.errors.AuthenticationError`；其他 HTTP 错误抛出 `pycsghub.errors.RequestError`。

```python
from pycsghub import (
    create_access_token,
    delete_access_token,
    list_access_tokens,
    refresh_access_token,
    set_access_token_status,
    update_access_token,
    whoami,
)

token = "your_access_token"
endpoint = "https://hub.opencsg.com"

info = whoami(token=token, endpoint=endpoint)
print(info["name"])

# 完整 secret 只在创建响应中返回一次，请立即保存。
secret = create_access_token(
    "ci-upload",
    token=token,
    endpoint=endpoint,
    expired_at="2027-01-01T00:00:00Z",  # 不传或传 None 表示永不过期
)
print(secret["token"])

tokens = list_access_tokens(token=token, endpoint=endpoint)
token_id = tokens[0]["id"]

update_access_token(token_id, name="ci-upload-renamed", token=token, endpoint=endpoint)
update_access_token(token_id, expired_at=None, token=token, endpoint=endpoint)  # 清除过期时间
set_access_token_status(token_id, active=False, token=token, endpoint=endpoint)  # 禁用
set_access_token_status(token_id, active=True, token=token, endpoint=endpoint)   # 启用

# 刷新会返回新的 secret，旧 secret 立即失效。
rotated = refresh_access_token(token_id, token=token, endpoint=endpoint)
print(rotated["token"])

delete_access_token(token_id, token=token, endpoint=endpoint)
```

已知账号名时，所有函数都可传入 `username=`，跳过 `whoami()` 查询。

### 不下载快照浏览仓库文件

`pycsghub.repo_files`（也可直接从 `pycsghub` 导入）提供只读的仓库文件浏览接口，底层调用 CSGHub 服务端的 `tree`、`resolve` 和 `last_commit` 端点，不会写入本地缓存。支持全部仓库类型：`model`、`dataset`、`space`、`code`、`mcp`、`skill`。

- `list_repo_files(repo_id, repo_type="model", revision=None, path=None, endpoint=None, token=None)` 返回 `list[FileInfo]`，每项包含 `path`、`size`、`type` 字段。
- `read_repo_file(repo_id, path_in_repo, repo_type="model", revision=None, endpoint=None, token=None)` 返回原始 `bytes`，文本文件可直接通过 `.decode("utf-8")` 解码，LFS 和二进制文件也会返回真实内容。
- `get_last_commit(repo_id, repo_type="model", revision=None, endpoint=None, token=None)` 返回 `CommitInfo`，包含 `id`、`message`、`author`、`time` 字段。revision 不存在时会抛出 `pycsghub.errors.RequestError`。

`revision` 对应服务端的 `ref` 查询参数（分支、标签或提交）；不传时使用服务端默认分支。数据集的 `tree` 和文件内容（`resolve`）端点需要登录，请传入 token 或设置 `CSGHUB_TOKEN` / token 文件。HTTP 401/403 会抛出 `pycsghub.errors.AuthenticationError`，其他 HTTP 错误抛出 `pycsghub.errors.RequestError`。

```python
from pycsghub import get_last_commit, list_repo_files, read_repo_file
from pycsghub.repository import Repository

files = list_repo_files("OpenCSG/csg-wukong-1B", revision="main", path="configs")
for item in files:
    print(item.path, item.size, item.type)

content = read_repo_file("OpenCSG/csg-wukong-1B", "config.json")
print(content.decode("utf-8"))

commit = get_last_commit("OpenCSG/csg-wukong-1B")
print(commit.id, commit.author, commit.time, commit.message)

# Repository 提供同名方法，branch_name 作为默认 revision。
repo = Repository(
    repo_id="OpenCSG/my-dataset",
    repo_type="dataset",
    branch_name="main",
    token="your_access_token",
    endpoint="https://hub.opencsg.com",
)
repo.list_repo_files(path="data")
repo.read_repo_file("data/train.jsonl")
repo.get_last_commit()
```

三个函数都支持 `endpoint=` 和 `token=` 参数；不传时与其他 SDK 接口使用相同的解析规则。`Repository` 的同名方法可通过 `revision=` 覆盖默认的 `branch_name`；仅用于浏览时，构造 `Repository` 可以不传 `upload_path`。
