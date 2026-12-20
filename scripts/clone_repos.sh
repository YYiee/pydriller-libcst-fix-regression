#!/usr/bin/env bash
# 克隆三个研究对象仓库到 repos/（本地复现 analyze-tests 时需要）
set -e
mkdir -p repos
[ -d repos/pytest ] || git clone https://github.com/pytest-dev/pytest.git repos/pytest
[ -d repos/requests ] || git clone https://github.com/psf/requests.git repos/requests
[ -d repos/attrs ] || git clone https://github.com/python-attrs/attrs.git repos/attrs
echo "repos cloned. 快照 HEAD 见 data/raw/projects_meta.csv"
