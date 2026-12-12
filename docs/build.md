# Windows x64 构建与测试

## 运行源码

使用官方 CPython 3.12 x64、当前 Windows 的 .NET Framework 4.8 和 WebView2。建议解压到短路径。以下命令在项目根目录的 PowerShell 中运行。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --no-deps -r requirements-win64.lock
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe app.py
```

requirements.txt 是直接依赖列表，requirements-win64.lock 列出本版本在 Windows x64 上实际使用的 42 个包。固定版本尚未固定每个下载文件的哈希。请使用可信包源和全新的虚拟环境。

## 验证与本地打包

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe docs\demo.py
.\.venv\Scripts\python.exe build_runtime.py
.\.venv\Scripts\python.exe package_portable.py
Get-FileHash -Algorithm SHA256 dist\*.zip
```

demo.py 需要本机 Edge。它会用离线演示数据重建阅读和更新截图。build_runtime.py 首次从 python.org 获取 CPython 3.12.10 嵌入式 ZIP，在校验后从锁定依赖的安装记录收集文件，输出 build/runtime.zip。构建器不使用用户的订阅、浏览器资料或转写模型。package_portable.py 调用 .NET Framework 的 csc.exe 编译启动器并加入应用与许可文件。请保留完整目录结构，核对 dist/SHA256SUMS.txt。

更新依赖后请重新构建运行环境，核对 build/DEPENDENCIES.tsv 与仓库清单。执行二进制分发前请阅读 [第三方声明](../THIRD_PARTY_NOTICES.md) 并完成分发检查。

## 独立验收

在没有 Python 和 D 盘的 Windows x64 环境中完整解压，双击阅存.exe。确认首次启动无订阅，添加测试来源，检查重复更新、登录、下载、离线转写、附件引用和批量操作。使用临时目录测试删除与冲突。对照设置中的版本号。不要提交测试账户、真实媒体、密钥或用户数据。
