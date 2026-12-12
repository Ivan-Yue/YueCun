阅存 · Windows x64 便携版

请完整解压到较短的本地目录（例如 C:\Apps\YueCun），双击「阅存.exe」。请保留同目录下的 app 和 runtime 文件夹。
无需安装 Python，无初始化向导。建议 Windows 10/11 x64，需系统具备 .NET Framework 4.8、Microsoft Edge WebView2 及 Microsoft Visual C++ 2015–2022 x64 运行库。抖音使用 Microsoft Edge。

1. 点击「添加网址」，选择 X 或抖音，填写名称、博主主页链接和笔记存储路径。会在该路径下按自定义名称创建子目录。不同订阅可指定不同的本地盘符和路径。
2. X 仅收录 Articles。抖音需要使用自己的账号登录。首次使用本地 Whisper 转写时，需联网下载所选模型。也可在设置中自行配置兼容的转写 API，云端服务可能收费。
3. 第一次点击「一键入库」时输入知识库根目录或 Raw 目录。程序会记住路径，并在必要时创建 Raw。确认笔记名称后再复制，图片和视频放入 Raw\assets。无须安装 Obsidian。
4. 删除本地笔记会删除原件和专属附件。已入库的副本保留。

该 ZIP 不含订阅、笔记、登录信息、API 密钥及语音模型。运行后，订阅、配置、登录及缓存保存在当前 Windows 用户的 %LOCALAPPDATA%\YueCun 目录，笔记保存在你指定的位置。请用原始 ZIP 分发。
第三方组件清单见 THIRD_PARTY_NOTICES.md 和 DEPENDENCIES.tsv。
