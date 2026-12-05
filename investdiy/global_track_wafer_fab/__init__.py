"""Global advanced-node semiconductor wafer fab tracker (logic and memory)."""

TOOL = {
    "slug": "global-track-wafer-fab",
    "visibility": "public",
    "title": "全球晶圆厂数据跟踪",
    "title_en": "Global Wafer Fab Tracker",
    "description": "在世界地图上跟踪全球主要先进制程晶圆厂（覆盖先进逻辑、DRAM/HBM 与 3D NAND）的分布、制程节点、光刻技术、产能与建设进展。",
    "description_en": "Maps major global advanced-node wafer fabs across leading-edge logic, DRAM/HBM and 3D NAND with locations, process nodes, lithography, wafer capacity and status.",
    "kind": "数据跟踪",
    "kind_en": "Tracker",
    "update": "python -m investdiy.global_track_wafer_fab",
    "asof_file": "data/out/summary.csv",
    "max_stale_days": 365,
}
