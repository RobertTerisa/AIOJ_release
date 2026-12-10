# AIOJ 使用说明

**事先声明！本项目的 readme.md、idea、AGENTS.md 由本人起草，其中 `week_log/` 下的题号文件夹是个人测试用代码；其余部分由 AI 生成。**


一.项目简介
本项目基于Deepseek Harness开发，支持通过LLM阅读题目以生成样例，并将用户代码和正确答案进行对拍进行测评并结合具体样例进行讲题。具体评测受本机影响，不代表OJ结果。


二.项目架构
 - diff_runner:对拍器本体，内部的 README.md 提供了单独使用此对拍器的相关注意事项，AGENT_USAGE.md 是面向 agent 的对拍器使用指南。对拍器已拆分为多个模块（diff_runner.py、config.py、data_class.py、data_generation.py、readmd.py）。
 - generator:数据生成路由层，包含 router.py、v3 生成计划器 generation_planner.py、cutter、校验、发布和 C++ 生成器。题目级 `<题号>.generator.json` 与 `<题号>.cutter.py` 放在题目目录；C++ 生成器源码/编译产物在工具仓库 `generator/` 下；旧 Python 生成器放在工作区配置的 `generators_dir` 下。工具仓库本身不放题号文件；唯一例外是 `week_log/` 文件夹，用于存放每周任务所需的题目材料（含二进制产物）。
 - discussion_records:用于存放人机交互记录
 - evaluation_records:用于存放对拍记录
 - test_data:用于存放生成器生成的对拍数据
 - AGENTS.md
 - scripts:用于拦截模型默认输出代码段行为

三.项目使用说明
1. 将scripts中的monitor-plugin文件夹放入.dsh/profile/desktop , 再向cordis.patch.yml加入以下代码以启动拦截:
   ```
    insert:
      id: monitor
      name: './monitor-plugin/monitor.mjs'
   ```

2. 题目应建立 `<题号>/` 文件夹，放在 `aioj.workspace.json` 的 `problems_dirs` 所列目录内；文件夹名字即为题号，在文件夹内应放置3个文件：
   - 题号.cpp:该文件为用户所写的代码
   - 题号_correct.cpp或题号_solution.cpp:该文件为题解代码，用于对拍。
   - 题号.md:题面，用于生成数据。
  

3. 数据来源（未显式指定时按优先级从高到低）：
   - 显式 CLI：`--cases` / `--in-dir` / `--generator` / `--generator-exe`
   - 题目文件夹下的 `IN/*.in`
   - 默认 router：`generator/router.py` + `<题号>.generator.json`
   - 题目目录下的 `<题号>_generator.exe`
   - 工作区 `generators_dir` 或题目目录下的 `<题号>_generator.py`
  

4. 对拍器调用命令
    ```
    python diff_runner\diff_runner.py `
    --name <题号> `
    --problem-md <题号>\<题号>.md `
    --user <题号>\<题号>.cpp `
    --correct <题号>\<题号>_correct.cpp `
    --in-dir <题号>\IN `
    --timeout 1
    ```
    如果题解文件叫 <题号>_solution.cpp，
则把 --correct <题号>\<题号>_correct.cpp
改成 --correct <题号>\<题号>_solution.cpp


5. 生成器模式

    ```
    python diff_runner\diff_runner.py `
    --name <题号> `
    --problem-md <题号>\<题号>.md `
    --user <题号>\<题号>.cpp `
    --correct <题号>\<题号>_correct.cpp `
    --generator <generators_dir>\<题号>_generator.py `
    --seed 123 `
    --timeout 1
    ```


    显式数据来源一次只能指定一个；未指定时由对拍器按上面的优先级自动发现
6. `--in-dir` / `--generator` 旧流程会把用例保存至 `<data_dir>\<题号>\cases.json`；router 模式只写 `<data_dir>\<题号>\*.in`（不写 `cases.json`），`--no-cases-json` 可关闭旧流程的保存。
7. 评测记录会自动保存到 `<records_dir>\<题号>\<题号>_diff_<时间戳>_submission_<次数>.md`（无工作区配置时 `records_dir` 默认为 `evaluation_records`）。

### 三.5 工作区配置（推荐）

从 v2 开始，AIOJ 支持把「工具本体」和「题目内容、评测产物」分开放置。

使用前先复制模板并重命名：

```powershell
copy template.aioj.workspace.json aioj.workspace.json
```

`aioj.workspace.json` 所在的目录就是**工作区根目录**。按需修改其中的路径即可，例如：

```json
{
  "problems_dirs": [
    "D:/ICPC case/Judge",
    "D:/ICPC case/Luogu"
  ],
  "generators_dir": "D:/ICPC case/Judge/generators",
  "discussion_dir": "D:/ICPC case/Judge/discussion_records",
  "records_dir": "D:/ICPC case/Judge/evaluation_records",
  "data_dir": "D:/ICPC case/Judge/test_data",
  "timeout": 1,
  "compiler": "g++",
  "std": "c++17"
}
```

字段说明：

| 字段 | 是否必填 | 默认值 | 说明 |
|---|---|---|---|
| `workspace` | 否 | 配置文件所在目录 | 其他相对路径的基准 |
| `problems_dirs` | 建议填 | 工作区根目录 | 题目文件夹集合，数组，按顺序查找 |
| `problems_dir` | 否 | - | 旧的单路径写法，仍兼容 |
| `generators_dir` | 否 | `<工作区>/generators` | 生成器目录 |
| `discussion_dir` | 否 | `<工作区>/discussion_records` | 讨论整理目录 |
| `records_dir` | 否 | `<工作区>/evaluation_records` | 评测记录目录 |
| `data_dir` | 否 | `<工作区>/test_data` | 测试数据目录 |
| `timeout` | 否 | `1` | 默认超时秒数 |
| `compiler` | 否 | `g++` | C++ 编译器 |
| `std` | 否 | `c++17` | C++ 标准 |

路径解析规则：

- 绝对路径直接使用；
- 相对路径相对于 `workspace` 解析；
- 命令行参数优先于配置文件。

推荐调用方式：

```powershell
python <工具目录>\diff_runner\diff_runner.py `
  --workspace-config aioj.workspace.json `
  --name <题号>
```

如果当前目录就是工作区根目录，可以省略 `--workspace-config`，工具会自动读取当前目录的 `aioj.workspace.json`：

```powershell
python <工具目录>\diff_runner\diff_runner.py --name <题号>
```

题目定位规则：

- 按 `problems_dirs` 顺序查找第一个存在的 `<题号>/`；
- 题面：`<题号>/<题号>.md`；
- 用户代码：`<题号>/<题号>.cpp`；
- 题解：优先 `<题号>_correct.cpp`，找不到则回退 `<题号>_solution.cpp`；
- 数据来源：显式 CLI > `IN/*.in` > 默认 router + `<题号>.generator.json` > 题目目录 `<题号>_generator.exe` > `generators_dir` 或题目目录下的 `<题号>_generator.py`；
- 散装单文件（`<题号>.cpp` 直接放在平台目录里）暂不支持对拍，需要先整理成 `<题号>/` 结构。

产物默认落点：

- 测试数据：旧流程为 `<data_dir>/<题号>/cases.json`；router 模式为 `<data_dir>/<题号>/*.in`
- 评测记录：`<records_dir>/<题号>/<题号>_diff_<时间戳>_submission_<次数>.md`
- 讨论整理：`<discussion_dir>/<题号>/BUGLOG.md`（由 Agent 手动写入，工具不会自动写）

注意：

- `aioj.workspace.json` 含本机绝对路径，已被 `.gitignore` 忽略，不要提交；
- 找不到工作区配置且只给 `--name` 时，工具会报错并提示复制模板；
- 如果显式提供全部文件路径，旧命令仍然可以运行；
- `discussion_records/` 默认整体被 `.gitignore` 忽略；如果希望把某个 `BUGLOG.md` 提交到仓库，需要手动 `git add -f` 或添加 ignore 例外。
- 可以通过题面中的 `<!-- AIOJ-META ... TL: 1.00s ... -->` 指定 Time Limit；当前只解析 `TL:` 数值（可带 `s`），Memory Limit 尚未实现。

  
### 三.6 新工作流：路由生成 `.in` → cutter 排版 → 对拍器消费

除了「`IN` 目录」和「旧 Python 生成器」，现在多了一条默认路径：由工具自带的**路由器**读题目的 `<题号>.generator.json`；v3 下先由 `generator/generation_planner.py` 在内存中决定生成计划，再调用 C++ 生成器产出数据，最后由每题自己的 `<题号>.cutter.py` 排版成最终 `.in`。

需要的文件（都放在题目目录 `<problems_dirs 之一>/<题号>/` 下）：

| 文件 | 作用 |
|---|---|
| `<题号>.generator.json` | 声明约束（`constraints`）、输入格式（`input_format`）、样例回放数据（`samples`）；v3 的 `generation` 固定为 `{}`，实际生成计划由 `generator/generation_planner.py` 决定 |
| `<题号>.cutter.py` | 每题一个 `cut(problem, job, text) -> str`，决定 token 顺序、换行、`T`、下标偏移 |
| `generator/bin/<题型>/<生成器>.exe` | C++ 数据生成器（由负责人实现、编译、注册，Agent 不写） |

流程：

```text
<题号>.generator.json（v3 generation={}）──┐
generation_planner.py（v3 内存计划）───────┤
C++ 生成器（bin/…）────────────────────────┴─> router.py ─> 临时 .in
                                                              │
                                                              ▼
                                        <题号>.cutter.py ─> 最终 .in
                                                              │
                                                              ▼
                                        diff_runner ─> 编译/运行/比对 ─> 评测记录
```

命令（推荐直接依赖自动发现，只给题号）：

```powershell
python <工具目录>\diff_runner\diff_runner.py `
  --workspace-config aioj.workspace.json `
  --name <题号>
```

也可以显式指定入口：

```powershell
python <工具目录>\diff_runner\diff_runner.py `
  --name <题号> `
  --generator-exe <工具目录>\generator\router.py `
  --generator-params <题目目录>\<题号>.generator.json
```

与旧流程的差别：

- 数据落点：router 模式写 `<data_dir>/<题号>/*.in`，**不写 `cases.json`**；`--in-dir` / `--generator` 仍写 `cases.json`；
- 数据来源优先级：显式 CLI > `IN/*.in` > 默认 router + spec > `<题号>_generator.exe` > 旧 Python 生成器（`generators_dir` 或题目目录）；**显式 CLI 覆盖 IN**；
- 失败时：router 报错会直接终止并打印 `[router error]` / `[数据生成失败]`，**不会静默回退**到旧生成器；
- 评测记录会多出「数据来源 / 生成入口 / run_seed / manifest 路径」四项。

`aioj.workspace.json` 不需要为 router 增加任何字段：router 是工具侧默认入口，软绑死。

  
四.目前支持情况
- [x] 普通OJ题普通情况 
- [x] 普通OJ题极端情况
- [ ] 多解题目
- [ ] Special Judge外挂
- [ ] MLE检测
  该项目目前只支持非交互、批量输入输出的题目；不支持含语义约束题目






五.写在最后
这个项目起先是我在大一的某一天刷题的时候刷到UVA的题目，我自己没法注册账号还用不了Remote Judge，刚好电脑里有Deepseek Harness。我就让大肥鱼给我写个对拍器然后借用题解（我的博客里有提到）自己给自己评测一下，后来我觉得用LLM辅助学习算法很有意思，就让大肥鱼把对拍器的脚本单独整理出来复用，后面又编写Agent把我自己的学习流程和要点固定下来，就变成了现在这个Agent雏形。


