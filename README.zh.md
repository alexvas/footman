[ Русский ](README.md) | [ English ](README.en.md) | **中文**

# Footman

Footman 在 Docker 容器中以特权用户身份运行测试或其他已配置的命令，而无需向 MCP 客户端授予 Docker 访问权限。默认情况下，命令以容器内的 `root` 用户身份运行；如需使用其他用户，请设置 `user`。

## 运行测试

1. **准备宿主机和镜像。** 在_宿主机_上安装 Git、Docker 和带有 `venv` 和 pip 的 Python 3.14。请使用能够访问 Docker 守护进程的账户。准备好包含测试工具及所需依赖项的本地镜像。在 Footman 执行命令期间，容器必须保持运行。Footman 不会替你构建或拉取镜像。
2. **配置 Footman。** 将[配置示例](examples/footman.toml)复制到 Footman 本地检出目录下，命名为 `footman.toml`。将 `repository` 设为要测试的 Git 仓库检出目录，将 `image_id` 设为本地镜像 ID，并在 `command_argv` 中指定命令及其参数。将 `container_snapshot_directory` 设为_容器内_的绝对路径：其父目录必须存在，但该路径指向的目录本身必须不存在。将 `output_dir` 设为_宿主机_上位于仓库之外的路径。宿主机上的相对路径以 TOML 文件所在目录为基准。其他设置请参阅[配置参考](docs/configuration.md)。

   为你的项目选择一种 `command_argv` 配置：

   - **Python / pytest：**运行带有 `@pytest.mark.integration` 标记的测试：
     ```toml
     command_argv = ["python", "-m", "pytest", "-m", "integration"]
     ```
   - **Rust / Cargo：**仅运行 `tests/integration.rs` 中定义的 `integration` 测试目标：
     ```toml
     command_argv = ["cargo", "test", "--test", "integration"]
     ```
   - **JUnit 5 / Maven Surefire：**运行带有 `@Tag("integration")` 标记的测试：
     ```toml
     command_argv = ["mvn", "test", "-Dgroups=integration"]
     ```

3. **启动 MCP 服务。** 在_宿主机_上的 Footman 检出目录中运行：

   ```sh
   deployment=$(./scripts/deploy-footman) &&
     ./scripts/start-footman "$deployment" "$PWD/footman.toml"
   ```

   服务在前台运行，监听 `127.0.0.1` 上 TOML 文件指定的端口。按 Ctrl+C 停止服务，然后重新启动以使配置更改生效。
4. **发起运行请求。** 在要测试的仓库中，使用 `git add` 暂存更改。让客户端通过 Streamable HTTP 连接到 `/mcp`，然后调用 `run_privileged_command`。使用示例端口时，宿主机上的客户端访问 `http://127.0.0.1:8765/mcp`。如果 Pi 在客户机中运行，请按照 [MCP 客户端配置指南](docs/mcp.md)，通过从客户机到宿主机的受信任网络路径连接。客户端不能覆盖命令或运行用户。示例中的 `output_dir` 包含 `{phase}`，因此请用 `{"phase": "test"}` 调用该工具。

## 运行过程

1. **生成快照。** Footman 导出 `repository` 指定仓库的 Git 索引。快照包含已暂存的更改，不包含未暂存的更改或未跟踪的文件。运行测试前无需提交。
2. **复制快照。** Footman 从配置的镜像启动一个新容器，并将快照复制到 `container_snapshot_directory`。命令在副本上运行，不会直接在宿主机上的检出目录中运行。
3. **执行命令。** Footman 以配置的 `user` 身份，在 `working_directory` 中执行 `command_argv`。工作目录相对于复制后的快照；若要在快照根目录运行，请使用 `.`。
4. **保存结果。** Footman 将命令的标准输出和标准错误分别保存到 `stdout.txt` 和 `stderr.txt`。容器启动时的标准输出和标准错误分别写入 `startup-stdout.txt` 和 `startup-stderr.txt`。Footman 会尝试移除容器并清理临时快照，然后在 `result.json` 中记录运行结果、命令退出码（如果已获取）和清理状态。

## 查看结果

MCP 响应会报告运行结果以及可用文件在_宿主机_上的路径。打开 `resultPath` 指向的报告，并结合日志排查失败原因。文件保存在根据 `output_dir` 创建的运行目录中；现有运行目录不会被覆盖。`succeeded` 表示命令以退出码 `0` 退出，且此次运行顺利完成，包括结果保存和清理。Footman 不会解析测试输出，也不会统计测试数量。有关失败结果和未完成的运行，请参阅[结果保存说明](docs/results.md)。

只运行你信任的代码：特权容器不是安全沙箱。请将无需身份验证的 MCP 端点限制在受信任的环境内，并限制对结果文件的访问，因为其中可能包含敏感信息。
