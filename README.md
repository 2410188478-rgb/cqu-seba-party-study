# 红岩经管 · 党务微学堂

> **重庆大学经济与工商管理学院本科生第三党支部 · 轻量级线上学习与定时推送系统**  
> 学思想 · 强党性 · 重实践 · 建新功

这是一套专为本科生学生党支部打造的 **零费用、免服务器、手机微信友好** 的线上党务学习专栏系统。系统内置经管青年特色党务专题精读，支持自动抓取权威党媒要闻、自动发布静态学习网页，并在每期发布后向支委微信发送审阅提醒与“开箱即用”的微信群转发文案——支委核对无误后 **5 秒即可复制转发至支部微信群**，大幅减轻日常党务编排负担，也方便历届支委换届平滑交接。

---

## 一、项目简介与工作流图示

### 核心特性

- **零费用、零运维**：完全基于 GitHub Actions + GitHub Pages 免费托管，无需购买云服务器、域名或公众号认证。
- **零第三方依赖**：全部脚本仅使用 Python 3.9+ 标准库，不依赖 `pip install`，不会因依赖包过期导致失效。
- **微信内极速打开**：现代典雅党建风设计，零外部 CDN 资源，单页体积仅约 30–50 KB，支持字号切换、阅读进度条、核心要点摘录、思考题与往期关键词检索。
- **合规稳妥的“先审后发”**：不采用有封号风险的微信外挂机器人，而是由系统先推送至支委微信（支持 PushPlus 一对多同时推送给支书、组织委员、宣传委员），人工核对后再转发支部大群。

### 全自动工作流图示

```mermaid
flowchart LR
    A["⏰ GitHub Actions 定时触发<br/>(默认每周一 09:00)"] --> B["🔍 校验数据 & 抓取官媒<br/>人民网 / 共产党员网 / 求是网"]
    B --> C["🏗️ 生成本期静态网页<br/>专题精读 + 官媒速递 + 往期归档"]
    C --> D["🌐 自动部署 GitHub Pages<br/>永久存档 & 写回 archive.json"]
    D --> E["💬 PushPlus / Server酱<br/>推送支委微信（含现成文案）"]
    E --> F["✅ 支委点开链接核对<br/>5 秒复制转发至支部微信群"]
```

纯文本流程速览：

```text
[GitHub Actions 定时/手动触发]
   ├─► 1. validate_data.py      校验专题库与配置文件格式
   ├─► 2. fetch_official_news.py 抓取人民网 / 共产党员网 / 求是网党建要闻（失败自动降级）
   ├─► 3. build_site.py          生成本期网页、往期归档页及纯文本微信群文案，更新 archive.json
   ├─► 4. GitHub Pages Deploy    部署静态网页，确保链接实时可访问
   └─► 5. notify_push.py         发送微信提醒给支委 → 核对后 5 秒复制转发支部微信群
```

---

## 二、目录结构说明

标有 `★` 的文件是支委日常维护时可能会编辑的文件，其余脚本一般无需改动。

```text
cqu-seba-party-study/
├── README.md                          # 本使用与交接手册
├── .gitignore                         # Git 忽略规则（自动忽略构建产物 dist/ 与缓存文件）
├── .github/
│   └── workflows/
│       └── publish.yml                # ★ GitHub Actions 定时任务与部署推送流程（可调发布频率）
├── data/
│   ├── config.json                    # ★ 站点信息、寒暑假暂停开关、官媒源及推送文案模板
│   ├── topics.json                    # ★ 支部核心党务专题库（已预置 6 期高质量专题）
│   ├── archive.json                   # 历期发布归档记录（由系统自动更新并提交回仓库，一般勿手改）
│   └── latest_news_cache.json         # 官媒速递抓取缓存（运行时自动生成，不提交 Git）
├── scripts/
│   ├── validate_data.py               # JSON 数据格式与字段校验脚本
│   ├── fetch_official_news.py         # 官方党建媒体要闻抓取脚本（内置多源备用与容错降级）
│   ├── build_site.py                  # 静态网站生成器（输出 dist/ 与微信转发文案）
│   └── notify_push.py                 # 支委微信推送脚本（支持 PushPlus 一对多 / Server酱）
└── dist/                              # 构建产物目录（自动生成并发布到 GitHub Pages，不提交 Git）
    ├── index.html                     # 专栏首页（展示最新一期 + 往期检索）
    ├── issues/issue-001.html          # 各期永久存档页
    ├── wechat_message.txt             # 本期可直接复制的支部微信群纯文本公告
    ├── latest_meta.json               # 供推送脚本读取的本期元数据
    └── .nojekyll                      # 告知 GitHub Pages 直接托管纯静态 HTML
```

---

## 三、保姆级上线指南（4 步搞定，零费用）

哪怕此前没有编程经验，按照以下 4 步操作，**约 10 分钟即可正式上线运行**。

### 第 1 步：新建 GitHub 仓库并上传本项目代码

1. 登录 [GitHub](https://github.com/)（建议由支部宣传委员或组织委员注册，或建立支部专用账号方便换届交接）。
2. 点击页面右上角 **`+`** → **`New repository`**，填写信息：
   - **Repository name**：建议填 `cqu-seba-party-study`（也可以自定义，仅用英文、数字和短横线）。
   - **Visibility**：选择 **`Public`**（GitHub 免费版只有公开仓库才能免费开启 GitHub Pages）。
   - 其他保持默认不勾选，点击 **`Create repository`**。

> ⚠️ **信息安全提醒**：因为公开仓库代码所有人可见，请**切勿**在仓库任何文件中写入党员学号、手机号、身份证号、具体个人隐私信息或未公开的内部会议记录；本系统仅存放公开党务学习资料和官方新闻链接。

3. **上传代码到刚刚建好的仓库**（以下两种方式任选其一）：
   - **方式 A（命令行，推荐）**：在本地打开终端，进入本项目文件夹并执行（将 `<你的GitHub用户名>` 替换为实际用户名）：
     ```bash
     cd /Users/mcyc/Desktop/cqu-seba-party-study
     git init
     git branch -M main
     git add .
     git commit -m "init: 初始化红岩经管党务微学堂系统"
     git remote add origin https://github.com/<你的GitHub用户名>/cqu-seba-party-study.git
     git push -u origin main
     ```
   - **方式 B（纯网页上传，零命令）**：在新建的空白仓库页面点击 `uploading an existing file`，将项目内除 `dist/` 外的所有文件与文件夹（注意要包含 `.github/workflows/publish.yml`）拖拽上传并提交即可。

> 💡 **关于站点链接**：上线时**不需要**手动修改 `data/config.json` 里的 `site_url` 占位符！工作流会自动将其识别并替换为你的真实网址 `https://<你的GitHub用户名>.github.io/<仓库名>/`。当然，如果你日后绑定了自定义域名，也可以手动把 `data/config.json` 中的 `site_url` 改为你的域名。

---

### 第 2 步：开启 GitHub Pages + 配置 Workflow 写权限

这一步非常重要，只需操作一次：

1. **开启 GitHub Pages（选择 GitHub Actions 模式）**：
   - 在仓库页面顶部点击 **`Settings`**（设置）→ 左侧菜单点击 **`Pages`**。
   - 在 **Build and deployment** 区域的 **Source** 下拉框中，选择 **`GitHub Actions`**（⚠️ 不要选 `Deploy from a branch`）。
2. **开启工作流写权限（让系统能自动保存历期归档 `data/archive.json`）**：
   - 仍在 **`Settings`** 页面，左侧菜单点击 **`Actions`** → **`General`**。
   - 向下滚动找到 **Workflow permissions**，勾选 **`Read and write permissions`**，然后点击底部的 **`Save`** 按钮保存。

---

### 第 3 步：配置微信提醒通道并填入 GitHub Secrets

为了让每期网页更新后**第一时间通过微信提醒支委**，推荐配置 **PushPlus（推送加）** 或 **Server酱 Turbo**（二选一即可，两者都配则会同时推送）。

#### 方案 A：PushPlus（强烈推荐，支持支委多人同时接收）

1. 用微信扫码登录 [PushPlus 官网](https://www.pushplus.plus/)，按提示关注 PushPlus 微信公众号。
2. 登录后在首页即可看到你的个人 **`token`**（一串字母和数字），复制备用。
3. **【强烈推荐】开启“一对多群组推送”（让支书 + 组织委员 + 宣传委员同步收到提醒，换届零成本交接）**：
   - 在 PushPlus 左侧菜单进入 **`发送消息` → `一对多推送` → `群组管理`**。
   - 点击新建群组，填写群组名称（如 `重大经管本科生三支部支委组`）和自定义群组编码（如 `cqu_seba_3rd`，这就是后面要填的 `PUSHPLUS_TOPIC`）。
   - 生成该群组的二维码，发给支部书记、组织委员、宣传委员微信扫码加入即可！
   - 以后支委换届时，新支委扫码进群、老支委退群即可无缝接棒，无需修改 GitHub 代码。

#### 方案 B：Server酱 Turbo（备选，个人接收）

1. 访问 [Server酱官网](https://sct.ftqq.com/)，使用微信扫码登录。
2. 在「SendKey」页面复制你的 **`SendKey`** 备用。

#### 将密钥安全填入 GitHub Secrets

1. 打开你的 GitHub 仓库 → 顶部 **`Settings`** → 左侧 **`Secrets and variables`** → **`Actions`**。
2. 在 **Repository secrets** 区域点击绿色按钮 **`New repository secret`**，按需添加以下密钥（密钥全程加密保管，不会暴露在公开代码中）：

| Secret 名称（严格区分大小写） | 是否必填 | 说明 |
| :--- | :---: | :--- |
| `PUSHPLUS_TOKEN` | 推荐填写 | PushPlus 官网首页复制的个人 `token` |
| `PUSHPLUS_TOPIC` | 选填 | PushPlus「一对多」群组编码；填了则推给群组内全部支委，留空则只推给 `token` 本人 |
| `SERVERCHAN_SENDKEY` | 选填 | Server酱 Turbo 的 `SendKey`（作为备选或双通道推送） |

> 💡 **提示**：如果暂时还没来得及配置上述 Secrets，也可以先跳过此步直接执行第 4 步试跑——网页依然会正常生成和部署到 GitHub Pages，系统只会在推送阶段打印友好提示而不会报错。

---

### 第 4 步：手动试跑一次，验证网页与微信推送

1. 进入仓库顶部 **`Actions`** 标签页。
2. 在左侧工作流列表中点击 **`党务微学堂 · 定时更新与推送`**。
3. 点击右侧灰色按钮 **`Run workflow`**，在弹出的面板中：
   - **mode**：保持默认的 `publish_next`（发布第 001 期并写入归档）
   - **topic_id**：留空（按顺序从 `topic-001` 开始）
   - **skip_push**：不勾选（测试完整微信推送）
   - **force_even_if_paused**：不勾选
   - 点击绿色 **`Run workflow`** 开始运行！
4. 等待约 **40–60 秒**，页面上依次亮起 3 个绿色对勾：
   - ✅ `构建静态网页与归档`
   - ✅ `部署至 GitHub Pages`
   - ✅ `推送支委微信提醒`
5. 检查验收：
   - 在 `部署至 GitHub Pages` 节点下方即可看到生成的正式网站链接（`https://<用户名>.github.io/<仓库名>/`），点击即可在手机或电脑浏览器查看第 001 期完整页面。
   - 打开微信，检查 PushPlus / Server酱 推送卡片：点击预览链接核对页面 → 长按复制虚线白框中的纯文本文案 → 转发至支部微信群！

至此，系统已正式投入全自动运行！之后每周一上午 09:00 左右系统都会自动发布下一期并微信提醒支委。

---

## 四、日常维护与交接指南（支委换届必读）

以下全部日常维护操作，**都可以直接在 GitHub 网页端完成**（点开对应文件 → 点右上角铅笔图标 ✏️ 编辑 → 点绿色 `Commit changes` 保存），无需在电脑安装任何开发工具。

### 1. 如何调整自动推送频率

打开文件 `.github/workflows/publish.yml`，找到顶部 `schedule:` 区域，按注释切换即可（把不需要的行前面加上 `#`，把需要启用的行前面的 `#` 删掉）。

GitHub Actions 定时使用 **UTC 国际标准时间**，**北京时间 = UTC + 8 小时**，常用对照表如下：

| 期望推送时间（北京时间） | 对应 `cron` 表达式 | 说明 |
| :--- | :--- | :--- |
| **每周一 09:00（默认）** | `'0 1 * * 1'` | 适合常规学期每周一次学习 |
| **每周一、周四 09:00** | `'0 1 * * 1,4'` | 适合主题教育集中学习期 |
| **每月 1 日和 15 日 09:00** | `'0 1 1,15 * *'` | 适合每半月一次专题学习 |
| **每天早上 08:00** | `'0 0 * * *'` | 适合短期高频打卡活动 |
| **每周五 18:00** | `'0 10 * * 5'` | 周末前提醒自主学习 |

### 2. 寒暑假如何一键暂停自动推送

寒暑假、考试周或支部活动调整期间，不想自动出刊和发微信提醒时：

1. 在 GitHub 上打开 `data/config.json` 并点击编辑。
2. 找到 `"schedule"` 段落，将 `"enabled"` 从 `true` 改为 `false`，并可顺手写明原因：
   ```json
   "schedule": {
     "enabled": false,
     "pause_reason": "2026年寒假暂停自动出刊，新学期开学第一周恢复",
     "description": "定时频率在 .github/workflows/publish.yml 中调整；寒暑假可将 enabled 改为 false 一键暂停自动出刊与推送"
   }
   ```
3. 保存提交即可。暂停期间即使定时任务触发，也不会新增期号、也不会打扰支委微信。
4. 新学期开学后，再将 `"enabled"` 改回 `true`、清空 `"pause_reason"` 即可恢复自动推送。

> 💡 如果暂停期间临时想加推一期重要学习内容，无需改动配置文件，直接在 `Actions → Run workflow` 中勾选 **`force_even_if_paused`** 即可临时强制发布一次！

### 3. 如何往 `data/topics.json` 新增一期专题

系统已内置 6 期高质量经管特色党务专题（`topic-001` 至 `topic-006`），会按 `order` 从小到大自动轮播。当支委想结合最新会议精神或学院特色活动新增一期专题（如 `topic-007`）时：

1. 打开 `data/topics.json`，在 `"topics": [ ... ]` 数组的最后一个对象后加上英文逗号 `,`，然后复制粘贴下面的标准模板并修改内容：

```json
    {
      "id": "topic-007",
      "order": 7,
      "title": "在此填写本期专题主标题",
      "subtitle": "在此填写一句话副标题",
      "category": "经管特色理论",
      "tags": ["标签一", "标签二", "青年担当"],
      "read_minutes": 5,
      "summary": "在此填写 80～140 字的本期学习导读，帮助支部成员快速把握学习重点。",
      "quote": {
        "text": "在此填写准确无误的权威文献原句或会议原文摘录。",
        "source": "——摘自《文献或讲话全称》"
      },
      "sections": [
        {
          "heading": "一、第一个小节标题",
          "paragraphs": [
            "第一段正文内容，建议每段简洁明快，便于手机微信端阅读。",
            "第二段正文内容，可结合重庆大学经管学子专业实践展开说明。"
          ],
          "highlights": [
            "核心要点 1：简明概括本节关键结论。",
            "核心要点 2：提炼可落实到日常学习的行动指引。"
          ]
        },
        {
          "heading": "二、第二个小节标题",
          "paragraphs": [
            "正文内容段落。"
          ],
          "highlights": [
            "核心要点 1：简明概括。"
          ]
        }
      ],
      "reflection_question": "结合经济与工商管理专业所学，谈谈作为学生党员/积极分子应如何在实际行动中践行本期精神？",
      "references": [
        {
          "title": "共产党员网权威专题入口",
          "url": "https://www.12371.cn/"
        },
        {
          "title": "中国共产党新闻网",
          "url": "https://cpc.people.com.cn/"
        }
      ]
    }
```

2. **填写注意事项**：
   - `id` 必须唯一（如 `topic-007`），`order` 按顺序递增。
   - 所有引号 `""`、逗号 `,`、冒号 `:`、括号 `{}` `[]` 必须使用**英文半角符号**。
   - `references` 中的链接必须以 `https://` 或 `http://` 开头，优先选用共产党员网、中国共产党新闻网、求是网、中国政府网等权威官方来源。
   - 修改完成后，本地可运行 `python3 scripts/validate_data.py` 校验；如果在 GitHub 网页直接修改，也可以马上点一次 `Actions → Run workflow`（选择 `mode: rebuild_only` + 勾选 `skip_push`），系统会自动运行 `validate_data.py`，若有语法错误会直接报出精确的行号和列号。
   - > 💡 当前精简版默认聚焦**核心专题精读 + 官媒速递 + 往期归档**，暂未开启随堂测验题；后续支部如需启用测验功能，可随时在此基础上扩展。

### 4. 如何临时加推指定一期（或仅重建网页）

进入仓库 **`Actions` → `党务微学堂 · 定时更新与推送` → `Run workflow`**：

- **临时加推指定某一期**（例如重大活动前想提前学习 `topic-005` 红岩精神专题）：
  - `mode` 选择 `publish_next`
  - `topic_id` 填入 `topic-005`
  - `skip_push` 不勾选
  - 点击运行即可立即生成新一期并微信通知支委！
- **仅修复错别字或调整配置，不想新增期号也不想发微信**：
  - `mode` 选择 `rebuild_only`
  - `topic_id` 留空
  - 勾选 `skip_push`
  - 点击运行即可静默重建并刷新网页。

### 5. 支委换届交接清单（4 件事交接完毕）

- [ ] **仓库权限移交**：在 GitHub 仓库 `Settings → Collaborators` 添加新一届支委账号（或移交支部专用 GitHub 账号密码与邮箱）。
- [ ] **PushPlus 群组换人**：让新一届支书、组织委员、宣传委员扫码加入 PushPlus 支委群组，上一届毕业学长学姐退出群组即可。
- [ ] **核对暂停开关与频率**：检查 `data/config.json` 中 `schedule.enabled` 与 `.github/workflows/publish.yml` 中 `cron` 频率是否符合新学期计划。
- [ ] **规划新学期专题**：查看 `data/topics.json` 现有 6 期专题，按学院党委新学期部署增补新专题。

---

## 五、本地运行与调试命令速查

如果在自己电脑上维护和预览，只需安装任意 **Python 3.9+**（macOS / Linux / Windows 均可，无需 `pip install` 任何包），在项目根目录下执行：

```bash
# 1. 校验 config.json / topics.json / archive.json 格式与内容是否合规
python3 scripts/validate_data.py

# 2. 抓取最新官方党建媒体要闻（生成 data/latest_news_cache.json）
python3 scripts/fetch_official_news.py

#    离线调试模式（不联网，直接复用已有缓存或使用官方媒体直达入口降级展示）
python3 scripts/fetch_official_news.py --offline

# 3. 本地无损预览构建（不改动 data/archive.json，适合改完文案后本地看效果）
python3 scripts/build_site.py --rebuild-only

#    模拟正式发布下一期（会写入 data/archive.json 并新增一期归档）
python3 scripts/build_site.py --publish-next

#    指定某个专题发布，或覆盖站点 URL / 无视寒暑假暂停开关
python3 scripts/build_site.py --publish-next --topic-id topic-003 --force --site-url https://example.github.io/cqu-seba-party-study/

# 4. 预览微信推送内容（Dry-Run 模式，不发真实网络请求，直接打印标题、HTML/Markdown 及微信群文案）
python3 scripts/notify_push.py --dry-run

#    本地测试真实推送（临时传入环境变量即可）
PUSHPLUS_TOKEN="你的Token" python3 scripts/notify_push.py

# 5. 启动本地预览服务器，在浏览器打开 http://localhost:8000 查看最终网页效果
python3 -m http.server 8000 -d dist
```

---

## 六、常见问题 FAQ

### Q1：为什么不做成自动发到支部微信群的机器人，而是“先推支委微信，再 5 秒转发”？
1. **账号零风险**：微信官方严厉打击第三方协议/外挂机器人，自动向微信群发消息极易导致个人微信号被限制甚至封号；而 PushPlus / Server酱 通过官方微信公众号模板消息合规送达支委，长期稳定安全。
2. **落实“先审后发”责任制**：支部宣传与学习材料发布前由支委花几秒钟点开链接核对一遍（确认排版正常、官媒链接无异常），再一键复制现成的纯文本文案转发大群，既省去了排版整理的时间，又守牢了内容把关底线。

### Q2：国内手机微信里打开 GitHub Pages 偶尔加载偏慢怎么办？
- 本系统已针对微信内置浏览器做了极致轻量化优化：**零外部字体、零外部 JS/CSS CDN、所有样式和交互脚本全部内联在单个 HTML 文件中（仅约 30–50 KB）**，通常一秒内即可完整打开。
- 如果偶发校园网 Wi-Fi 对 `github.io` 解析缓慢，建议切换至手机 4G/5G 流量刷新，一般即可秒开。
- 若支部有更高访问速度需求，也可将本仓库免费同步接入 **Cloudflare Pages**（将构建输出目录指向 `dist`，或配合自定义域名使用），并在 `data/config.json` 的 `site.site_url` 填入新域名即可。

### Q3：如果某天官方媒体网页改版或国外服务器抓取超时，工作流会报错崩溃吗？
- **不会崩溃**。`scripts/fetch_official_news.py` 内置了多重容错机制：每个官媒源都配置了主地址与多个备用地址，且单源超时或解析失败不会中断整体流程；即便全部官媒源因网络波动暂时无法抓取，脚本仍会正常退出，网页中的「官媒党建速递」模块会自动平滑展示 **共产党员网、中国共产党新闻网、求是网** 的权威直达入口卡片，本期专题精读和支委微信提醒照常发布。

### Q4：编辑 `data/topics.json` 或 `data/config.json` 时最容易踩哪些坑？写错符号怎么办？
最常见的 4 个小错误：
1. 在中文输入法下不小心打了中文引号 `“”` 或中文逗号 `，`（JSON 键名和结构符必须是英文半角 `""` 和 `,`）；
2. 数组或对象的最后一项后面多了一个多余的英文逗号 `,`；
3. 字符串内部直接按了回车换行（换行应写成 `\n` 或拆成两个段落元素）；
4. 新增专题的 `id` 与已有专题重复，或参考链接未写完整的 `https://` 前缀。

**排查方法**：每次修改完 JSON 后，运行 `python3 scripts/validate_data.py`（或在 GitHub Actions 点一次运行），脚本会自动用中文精准指出**第几行、第几列**出错以及具体字段问题，按提示修正即可。

### Q5：为什么周一设定的 09:00 定时推送，有时候 09:10 或 09:15 才收到微信提醒？
- 这是 GitHub Actions 免费托管定时任务的正常机制：每个整点前后全球触发的任务较多，GitHub 调度队列通常会有 **5～20 分钟** 的轻微延迟。
- 如果某天需要精准卡点发出，支委随时可以直接在仓库 `Actions` 页面点击 `Run workflow` 手动触发，1 分钟内即可送达微信。

---

*重庆大学经济与工商管理学院本科生第三党支部 · 红岩经管党务微学堂*
