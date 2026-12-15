# app-growth-toolkit

> **Public snapshot.** Real lead, conversation and metrics data live in a private repo and are not included; fixtures use fictional apps. Source: Python (uv, pytest, JSON-schema validated data contracts), 100+ tests.


Quy trình + công cụ phân phối (distribution) cho app Example Studio: Workflow Agent, Outreach Engine,
Portfolio Analytics, Review Ops, Store Growth Toolkit, schema và playbook.

- Dữ liệu (lead, hội thoại, số đo) KHÔNG ở đây → repo private `timi-portfolio` (đặt biến `TIMI_PORTFOLIO_DIR`, mặc định `../timi-portfolio`).
- SDK trong app → repo `ios-growth-kit` (Swift Package).
- Hợp đồng dữ liệu chung: `docs/CONTRACT.md` (nguồn sự thật duy nhất cho schema, trạng thái, CLI).

Chạy test: `uv sync && uv run pytest`.
