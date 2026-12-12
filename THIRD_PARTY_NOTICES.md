# 第三方软件与分发范围

本仓库的 MIT 许可仅适用于阅存贡献者拥有授权权利的原创部分。第三方依赖、外部下载的模型、平台内容与各自商标由其权利人保留。仓库不附带浏览器资料、模型、第三方程序二进制或平台文章。

## 源码依赖

- Python 3.12 x64。构建脚本从 [Python 官网](https://www.python.org/downloads/release/python-31210/) 下载嵌入式发行包，校验 SHA-256 并修改 python312._pth 以加载应用和依赖。发行包内保留 runtime/LICENSE.txt。参阅 [Python 许可](https://docs.python.org/3.12/license.html)。
- [pywebview](https://github.com/r0x0r/pywebview) 与 pythonnet 提供桌面窗口。Windows 需要 Edge WebView2。Playwright 用于操作本机 Edge，包含独立驱动和 Node 运行环境。
- feedparser、Beautiful Soup、markdownify、markdown-it-py 负责解析与排版。PyAV、Faster Whisper、CTranslate2、ONNX Runtime、NumPy 等用于视频与语音。
- 版本与上游项目见 requirements-win64.lock 和 DEPENDENCIES.tsv。清单中的许可名提取自安装包元数据，可能缺失或与文件级声明不同。clr_loader 0.3.1 的 licenses/LICENSE 为 MIT。构建会保留已安装包自带的许可与声明，并在 notices/ 中补充 [CTranslate2 4.9.2](https://github.com/OpenNMT/CTranslate2/blob/v4.9.2/LICENSE) 与 [tokenizers 0.23.3](https://pypi.org/project/tokenizers/0.23.3/) 的许可文本。
- 本地模型由用户按需下载，须按所选模型的许可使用。X 文章读取依赖第三方 FxEmbed 服务。平台内容与服务条款独立于应用许可。

## Windows 本地测试包

当前构建只供本地验证，尚未通过公开二进制分发检查。分发者需针对最终包逐项核实以下项目。

1. PyAV 19.1.0 的 av.libs 包含 FFmpeg、libx264、libx265 等动态库。已检查的 Windows 构建中 avcodec_license 返回 LGPL version 3 or later，同时配置启用 libx264 与 libx265。须确认每个库的实际构建、适用条款、对应源代码、构建材料及声明，必要时替换构建。参阅 [FFmpeg 说明](https://ffmpeg.org/legal.html) 与 [PyAV 构建项目](https://github.com/PyAV-Org/pyav-ffmpeg)。
2. CTranslate2 的 Windows wheel 自带 cudnn64_9.dll 和 libiomp5md.dll。CPU 推理时也会随包分发。核对 [cuDNN 9.10.2 许可入口](https://docs.nvidia.com/deeplearning/cudnn/backend/v9.10.2/reference/eula.html)、Intel 运行库许可和相应声明，或改用不含这些库的构建。
3. 复核 pywebview 所带 Microsoft 组件、Playwright 驱动、其他原生库及其许可附件。proxy_tools 0.1.0 的元数据与源文件声明有差异，sgmllib3k 1.0.0 的安装包未附独立许可文件。公开分发前应取得适用条款或移除相应组件。
4. 最终成品需要重新生成清单、校验值并在干净机器上测试。在完成上述检查前，不要把本地测试包作为公开下载附件。
