# 南信大公告助手

用自然语言筛选南京信息工程大学公告。例如：

> 用 $nuist-bulletin 找适合计算机专业大二学生、还没截止的比赛，排除讲座，按报名截止时间排序，附上原文。

AI 理解需求、核对资格与期限。Python 读取公开公告、普通正文和内嵌文字型 PDF，返回 JSON。无需另配模型密钥。动态页、扫描件和未读附件需人工核实。

## 安装

在仓库根目录运行（PowerShell，Python 3.10+）：

~~~powershell
python -m pip install -r requirements.txt
Copy-Item -Recurse -Force skills/nuist-bulletin "$HOME/.codex/skills/"
~~~

新会话中使用上面的提问。其他可执行脚本的 AI 可读取 [技能说明](skills/nuist-bulletin/SKILL.md)。

## 命令行

~~~powershell
python main.py search
python main.py search --pages 3 --any 竞赛 --any 比赛 --exclude 讲座
python main.py search --org 财务处 --start 2026-12-01
python main.py detail "https://bulletin.nuist.edu.cn/content.jsp?urltype=news.NewsContentUrl&wbtreeid=1015&wbnewsid=58571"
~~~

默认读取首页，无日期限制。用 --page 加 next_page 继续查历史，每批最多 20 页。列表筛选只查标题、分类、发布单位，正文条件交给 AI 读详情判断。详情 status 为 read、partial 或 unread。搜索范围以实际页数为准。

旧版菜单与自动写入 Markdown 已改为 JSON 命令行，已有 data 文件保留。
