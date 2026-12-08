"""Review creation and Markdown export."""

from __future__ import annotations

import json
import secrets
from datetime import datetime, timezone

from change_guard.app.diff import parse_diff
from change_guard.app.impact import build_edges, impact_chain
from change_guard.app.rules import base_and_head_symbols, build_checklist, build_findings, risk_level
from change_guard.domain.errors import ValidationFailure
from change_guard.domain.records import ChecklistItem, Review
from change_guard.ports.boundaries import GitPort, ReviewStorePort

MAX_GRAPH_FILES = 320
PROJECT_AUTHOR = {
    "name": "小米",
    "github": "@wushiyi105-jpg",
    "phone": "17612850106",
}


class ReviewService:
    def __init__(self, git: GitPort, store: ReviewStorePort) -> None:
        self.git = git
        self.store = store

    def create(self, repo_path: str, base_ref: str, head_ref: str, title: str) -> Review:
        base_sha = self.git.resolve(repo_path, base_ref)
        head_sha = self.git.resolve(repo_path, head_ref)
        if base_sha == head_sha:
            raise ValidationFailure("起点和终点是同一个提交，没有可评审的差异")
        diff_text = self.git.diff(repo_path, base_sha, head_sha)
        files = parse_diff(diff_text)
        if not files:
            raise ValidationFailure("两个修订之间没有文本差异")
        head_python = self.git.python_files(repo_path, head_sha)[:MAX_GRAPH_FILES]
        texts = {path: self.git.show(repo_path, head_sha, path) or "" for path in head_python}
        edges = build_edges(head_python, texts)
        impacts = impact_chain([file.path for file in files], edges)
        base_texts = {
            (file.old_path or file.path): self.git.show(repo_path, base_sha, file.old_path or file.path)
            for file in files if file.path.endswith(".py")
        }
        head_texts = {file.path: self.git.show(repo_path, head_sha, file.path)
                      for file in files if file.path.endswith(".py")}
        base_symbols, head_symbols = base_and_head_symbols(files, base_texts, head_texts)
        findings = build_findings(files, impacts, base_symbols, head_symbols)
        risk = risk_level(findings)
        additions = sum(file.additions for file in files)
        deletions = sum(file.deletions for file in files)
        summary = {
            "files": len(files),
            "additions": additions,
            "deletions": deletions,
            "impacts": len(impacts),
            "high": sum(1 for item in findings if item.severity == "high"),
            "medium": sum(1 for item in findings if item.severity == "medium"),
            "low": sum(1 for item in findings if item.severity == "low"),
            "python_scanned": len(head_python),
        }
        review = Review(
            id=f"rev_{secrets.token_hex(6)}",
            title=(title.strip() or f"{base_ref} → {head_ref}")[:160],
            repo_path=repo_path,
            base_ref=base_ref.strip(),
            head_ref=head_ref.strip(),
            base_sha=base_sha,
            head_sha=head_sha,
            status="facts_ready",
            risk=risk,
            created_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            summary=summary,
            files=files,
            impacts=impacts,
            findings=findings,
            checklist=[ChecklistItem(**item) for item in build_checklist(findings)],
        )
        self.store.save(review)
        return review

    @staticmethod
    def _require_model_review(model_review: dict | None) -> dict:
        if not model_review or model_review.get("status") != "succeeded":
            raise ValueError("正式报告需要一次已成功的模型复核任务")
        return model_review

    @staticmethod
    def export_markdown(review: dict, display_name: str, role: str,
                        model_review: dict) -> str:
        model = ReviewService._require_model_review(model_review)
        summary = review["summary"]
        lines = [
            f"# {review['title']}",
            "",
            f"- 报告署名：{display_name}（{role}）",
            f"- 仓库：`{review['repo_path']}`",
            f"- 范围：`{review['base_sha'][:12]}` → `{review['head_sha'][:12]}`",
            f"- 风险：**{review['risk'].upper()}** · {summary['files']} 文件 · +{summary['additions']}/-{summary['deletions']} · {summary['impacts']} 个反向依赖",
            "",
            "## 正式结论（模型复核）",
            "",
            f"- 复核任务：`{model['task_id']}`",
            f"- 模型：`{model['model']}` · 配置 v{model['config_version']} · {model['calls_used']}/{model['budget_calls']} 次调用",
            f"- 生成时间：`{model['generated_at']}` · 校验状态：succeeded / 非部分完成",
            "",
            "### 优先复核判断",
            "",
        ]
        if model["judgments"]:
            for item in model["judgments"]:
                lines.append(f"- **{item['priority'].upper()}** `{item['finding_id']}`：{item['reason']}")
                for evidence in item.get("evidence", [])[:3]:
                    lines.append(f"  - 依据：`{evidence}`")
        else:
            lines.append("- 模型没有给出优先级判断；仍需人工查看规则事实。")
        lines += ["", "### 影响解释", ""]
        if model["explanations"]:
            for item in model["explanations"]:
                lines.append(f"- `{item['path']}:{item['line']}`（{item['confidence']}）：{item['why']}")
        else:
            lines.append("- 模型没有补充影响解释。")
        lines += ["", "### 补充复核意见与验证动作", ""]
        if model["suggestions"]:
            for item in model["suggestions"]:
                lines.append(f"- **{item['title']}**：{item['detail']}")
                for step in item.get("checklist", [])[:5]:
                    lines.append(f"  - {step}")
        else:
            lines.append("- 模型没有新增复核意见。")
        if model.get("revised_checklist"):
            lines += ["", "模型补充的验证动作："]
            lines += [f"- {step}" for step in model["revised_checklist"]]
        lines += ["", "### 工具观察与反馈", ""]
        if model.get("feedback"):
            for item in model["feedback"]:
                lines.append(f"- `{item['tool']}`：{item['observation']} → {item['effect']}；下一步：{item['next']}")
        else:
            lines.append("- 模型没有第二轮工具反馈。")
        lines += ["", "### 待核实", ""]
        if model.get("uncertainties"):
            lines += [f"- {item}" for item in model["uncertainties"]]
        else:
            lines.append("- 模型没有留下待核实项；这不等于静态事实已被运行时验证。")

        lines += ["", "## 规则事实（确定性检查）", ""]
        for finding in review["findings"]:
            lines.append(f"- **{finding['severity'].upper()}** {finding['title']}：{finding['detail']}")
            for item in finding["evidence"][:3]:
                lines.append(f"  - 依据 `{item['path']}:{item['line']}`（{item['side']}）：{item['text']}")
        lines += ["", "## 影响链", ""]
        if review["impacts"]:
            for item in review["impacts"]:
                lines.append(f"- `{item['path']}:{item['line']}` 距离 {item['distance']}：{item['evidence']}")
        else:
            lines.append("- 未找到静态反向依赖；这不证明运行时没有调用。")
        lines += ["", "## 验证清单", ""]
        for item in review["checklist"]:
            lines.append(f"- [{'x' if item['done'] else ' '}] {item['text']}（{item['reason']}）")
        lines += [
            "",
            "---",
            f"报告署名：{display_name}（{role}）",
            f"项目作者：{PROJECT_AUTHOR['name']} · {PROJECT_AUTHOR['github']} · {PROJECT_AUTHOR['phone']}",
            "由 Change Guard 生成；正式结论由经校验的模型复核解锁，规则事实与模型结论分开；不执行目标代码。",
        ]
        return "\n".join(lines)

    @staticmethod
    def export_json(review: dict, display_name: str, role: str,
                    model_review: dict) -> str:
        model = ReviewService._require_model_review(model_review)
        payload = {
            "export_version": 2,
            "finalized": True,
            "generated_by": "Change Guard",
            "signature": {
                "report_display_name": display_name,
                "report_role": role,
                "project_author": PROJECT_AUTHOR,
            },
            "model_gate": {
                "task_id": model["task_id"],
                "model": model["model"],
                "config_version": model["config_version"],
                "generated_at": model["generated_at"],
                "calls_used": model["calls_used"],
                "budget_calls": model["budget_calls"],
                "partial": False,
            },
            "model_review": model,
            "review": review,
        }
        return json.dumps(payload, ensure_ascii=False, indent=2)
