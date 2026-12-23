# Overcooked2-Coop-AI

《胡闹厨房 2》实时协作 AI 实验。将已有仿真策略接入 Windows 游戏客户端，重点是状态采集、动作适配、双角色调度与离线回归。

## 系统结构

- oc2_state/ 下的 C# 插件通过 BepInEx 采集游戏状态，通过 UDP 与 Python 端通信。
- kitchen_agent.py 是实机入口。kitchen_routes.py、kitchen_plan.py 和 kitchen_deadlines.py 负责路径规划、任务依赖和时间约束。
- 离线测试使用 oc2_state/ 内两份 JSON、JSONL 样本。test_player2_input.py 是实机输入工具，不在以下测试中。

## 离线验证

在 Windows、Python 3.12 环境中，进入仓库根目录运行以下命令。

    python -m unittest test_kitchen_routes test_kitchen_plan test_sushi test_sushi_motion test_sushi_queue test_sushi_dual test_tutorial test_fast test_dash

当前版本通过 56 项离线测试。测试不启动游戏。

## 实机依赖与范围

需自行准备 Windows 版游戏与 BepInEx。在 PowerShell 中运行以下命令，将路径替换为本机游戏目录。

    .\oc2_state\build.ps1 -g 'D:\Games\Overcooked! 2'

将生成的 oc2_state/StateProbe.dll 放入游戏目录下的 BepInEx/plugins。仓库不含游戏文件、原课程仿真工程和模型权重，依赖 demo_player2.load_agent 的模式需另行配置原工程和模型。离线测试不验证实机部署。

## 1-2 关实机记录

| 模式 | 单局得分 | 完成订单 | 失败订单 |
| --- | ---: | ---: | ---: |
| 人机协作 | 1064 | 13 | 0 |
| 双 AI 显式协作 | 788 | 10 | 0 |

以上为不同场次的单局记录，不能据此比较策略优劣。持物等待和多角色交接仍有优化空间。
