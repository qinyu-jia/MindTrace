# GitHub 上传清单

本目录 (`C:\projects\MindTrace-github`) 是从 `C:\projects\MindTrace` 复制出的**干净发布副本**，未修改原项目任何文件。

## 上传步骤

在 PowerShell 中进入本目录：

```powershell
cd C:\projects\MindTrace-github
git init -b main
git status
git add .
git commit -m "Initial public release: MindTrace V2/V3 traceable FPS agent platform"
```

在 GitHub 新建空仓库（不要勾选自动创建 README / .gitignore），然后关联并推送：

```powershell
git remote add origin https://github.com/<你的用户名>/<仓库名>.git
git push -u origin main
```

## 可选：开启 GitHub Pages 展示页

推送完成后，在 GitHub 仓库的 **Settings → Pages** 选择 `main` 分支根目录，即可直接访问：
- `/neoevo/mindtrace-brief.html`（简洁文字 + 结构图 + 配图说明页）
- `/experiments/v3-live/beacon/index.html`（灯塔第 20 场六次独立复算页）
- `/experiments/hub100/index.html`（V2 百局报告）

## 可选：大文件走 GitHub Release

以下文件已从 Git 仓库排除，如需对外提供下载，可挂到 GitHub Release：
- `C:\projects\MindTrace\publish\MindTrace-V3-offline.html`（约 69 MB，单文件离线工作台）
- `C:\projects\MindTrace\experiments\v3-live\report\episodes.csv`（约 18 MB，全量经历明细）
