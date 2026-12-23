"""兼容旧入口，使用同一套来源校验和汇总流程。"""
from import_reviewed_annotations import ROOT, rebuild


if __name__ == "__main__":
    rebuild(ROOT)
