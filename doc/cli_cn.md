## 命令行使用示例

```shell
# set env token on linux 
export CSGHUB_TOKEN=your_access_token

# set env token on window command
set CSGHUB_TOKEN=your_access_token

# set env token on window powershell
$env:CSGHUB_TOKEN="your_access_token"
```

### 示例命令使用在Linux或Window CMD环境

```shell
# 模型下载
csghub-cli download OpenCSG/csg-wukong-1B

# 下载单个文件
csghub-cli download OpenCSG/csg-wukong-1B config.json

# 预览下载内容（也可省略文件名以预览整个仓库）
csghub-cli download OpenCSG/csg-wukong-1B config.json --dry-run

# 模型下载时允许'*.json'模式的文件并忽略'*_config.json'模式的文件
csghub-cli download OpenCSG/csg-wukong-1B --allow-patterns "*.json" --ignore-patterns "*_config.json"

# 模型下载时允许'*.json'模式的文件并忽略'*_config.json'模式的文件到本地目录'/Users/hhwang/temp/wukong'
csghub-cli download OpenCSG/csg-wukong-1B --allow-patterns "*.json" --ignore-patterns "tokenizer.json" --local-dir /Users/hhwang/temp/wukong

# 数据集下载
csghub-cli download OpenCSG/chinese-fineweb-edu-v2 -t dataset

# 应用下载
csghub-cli download OpenCSG/csg-wukong-1B -t space

# 上传本地目录/Users/hhwang/temp/abc中的所有文件到远程仓库wanghh2000/model05
csghub-cli upload-large-folder wanghh2000/model05 /Users/hhwang/temp/abc

# 列出用户wanghh2000的推理实例
csghub-cli inference list -u wanghh2000

# 启动ID为1358使用模型wanghh2000/Qwen2.5-0.5B-Instruct的推理实例
csghub-cli inference start wanghh2000/Qwen2.5-0.5B-Instruct 1358

# 停止ID为1358使用模型wanghh2000/Qwen2.5-0.5B-Instruct的推理实例
csghub-cli inference stop wanghh2000/Qwen2.5-0.5B-Instruct 1358

# 列出用户wanghh2000的微调实例
csghub-cli finetune list -u wanghh2000

# 启动ID为326使用模型OpenCSG/csg-wukong-1B的微调实例
csghub-cli finetune start OpenCSG/csg-wukong-1B 326

# 停止ID为326使用模型OpenCSG/csg-wukong-1B的微调实例
csghub-cli finetune stop OpenCSG/csg-wukong-1B 326

# 上传单个文件到仓库目录folder1
csghub-cli upload wanghh2000/myprivate1 abc/3.txt folder1

# 上传本地目录'/Users/hhwang/temp/jsonl'到仓库'wanghh2000/m01'的默认分支根目录下
csghub-cli upload wanghh2000/m01 /Users/hhwang/temp/jsonl

# 上传本地目录'/Users/hhwang/temp/jsonl' 到仓库'wanghh2000/m04'的v2分支根目录下使用token'xxxxxx'
csghub-cli upload wanghh2000/m04 /Users/hhwang/temp/jsonl -k xxxxxx --revision v2

# 上传本地目录'/Users/hhwang/temp/jsonl'到仓库'wanghh2000/m01'的v1分支的'test/files'目录下
csghub-cli upload wanghh2000/m01 /Users/hhwang/temp/jsonl test/files --revision v1

# 上传本地目录'/Users/hhwang/temp/jsonl'到仓库'wanghh2000/m01'的默认分支'test/files'目录下并使用指定token
csghub-cli upload wanghh2000/m01 /Users/hhwang/temp/jsonl test/files -k xxxxxx

# 在当前工作目录启用大文件分片上传功能
csghub-cli lfs-enable-largefiles ./

# 查看csghub-sdk版本号
csghub-cli version

# 打印csghub-cli环境变量，如果需要提issue，请执行此命令，并且复制输出到issue中。
csghub-cli env

# 查看当前 token 对应的账号
csghub-cli whoami

# 列出个人访问令牌（secret 已掩码）
csghub-cli tokens list

# 创建令牌；secret 只显示一次，请立即保存
csghub-cli tokens create ci-upload --expires-at 2027-01-01T00:00:00Z

# 重命名令牌，或修改 / 清除过期时间
csghub-cli tokens update 12 --name ci-upload-renamed
csghub-cli tokens update 12 --expires-at 2028-01-01T00:00:00Z
csghub-cli tokens update 12 --clear-expiration

# 禁用、启用、刷新或删除令牌
csghub-cli tokens disable 12
csghub-cli tokens enable 12
csghub-cli tokens refresh 12
csghub-cli tokens revoke 12

# 所有账号相关子命令都支持 --help，并接受 -k/--token 与 -e/--endpoint
csghub-cli tokens create --help

# 不下载整个仓库，直接列出仓库文件（有文件大小时同时打印路径和大小）
csghub-cli ls OpenCSG/csg-wukong-1B

# 列出指定 revision 的子目录，或输出 JSON
csghub-cli ls OpenCSG/csg-wukong-1B -r main --path configs
csghub-cli ls OpenCSG/csg-wukong-1B --json

# 数据集的 tree/文件内容接口需要 token
csghub-cli ls OpenCSG/GitLab-DataSets-V1 -t dataset -k YOUR_TOKEN

# 将仓库文件原始内容输出到标准输出（二进制安全，可重定向）
csghub-cli cat OpenCSG/csg-wukong-1B config.json
csghub-cli cat OpenCSG/GitLab-DataSets-V1 data/file.jsonl -t dataset -k YOUR_TOKEN > file.jsonl
```

### 示例命令使用在Window Powershell环境

由于参数解析上的差异，在Windows PowerShell下请参考如下命令。

```
# 下载模型
csghub-cli download wanghh2000/MyMind-0.05B

# 过滤下载的文件
csghub-cli download wanghh2000/MyMind-0.05B --allow-patterns="*.json" --ignore-patterns="*_config.json"

# 下载数据集
csghub-cli download wanghh2000/data-refine2 -t dataset

```

注意：
- `csghub-cli ls` 与 `csghub-cli cat` 用于不下载完整快照浏览仓库文件。两者都支持 `-t` / `--repo-type`、`-r` / `--revision`、`-e` / `--endpoint`、`-k` / `--token`；`ls` 还支持 `--path` 与 `--json`。`cat` 将原始字节写入标准输出（二进制安全），出错时把错误信息写入标准错误并以退出码 1 结束。数据集的 `ls`/`cat` 需要传入有效 token，因为服务端的 dataset tree 和文件内容（`resolve`）接口要求登录。
- `csghub-cli whoami` 与 `csghub-cli tokens` 子命令使用与其他命令一致的 token 解析顺序（`-k` / `--token`，其次 `CSGHUB_TOKEN`，最后 token 文件）。令牌操作默认通过 `whoami()` 解析账号名，也可用 `-u` / `--username` 显式指定。
- `csghub-cli tokens create` 与 `csghub-cli tokens refresh` 仅在标准输出打印一次完整 secret，请立即保存；`revoke` 是 `delete` 的别名。
- `csghub-cli upload` 将在仓库和分支不存在时创建它们。默认分支为main。如果您想上传到特定分支，可以使用 --revision 选项。如果该分支不存在，将会被创建。如果分支已存在，文件将上传到该分支。
- `csghub-cli upload` 限制文件大小为4GB。如果您需要上传更大的文件，可以使用`csghub-cli upload-large-folder` 命令.

当使用`upload-large-folder`命令上传文件夹时，上传进度会在记录在上传目录`.cache`文件夹中用于支持断点续传，在上传完成前勿删除`.cache`文件夹。

如果服务端分片上传已过期或分片丢失，合并请求会持续失败。连续 10 次合并失败后，或服务端明确返回 4xx 拒绝请求时，SDK 会清除该文件的分片缓存并从头重新上传该文件。

文件默认下载路径为`~/.cache/csg/`
