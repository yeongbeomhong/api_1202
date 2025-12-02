# This code traces the pip libraries imported in this folder, or subfolder, or sub-subfolders' all ".py" files.
# Then, this code will exclude the python built-in library and ".py" files' mutual import.
# Then, the remaining libaries indicate "pip requirement list" to run mvp and api codes.
# This "pip requirement list" will be saved as ./requirements.txt 

import os
import ast
import subprocess
from pathlib import Path
import sys

try:
    from stdlib_list import stdlib_list  # pip install stdlib-list 필요
except ImportError:
    stdlib_list = None
    print("[INFO] stdlib-list 패키지가 없어 표준 라이브러리 제외 기능 제한됨. pip install stdlib-list 권장.")


BASE_DIR = Path.cwd()
MAX_DEPTH = 2

# --- 1. 현재 프로젝트 내부 모듈 수집 (custom imports 제거용) ---
def collect_project_modules():
    modules = set()
    for root, _, files in os.walk(BASE_DIR):
        depth = len(Path(root).relative_to(BASE_DIR).parts)
        if depth > MAX_DEPTH:
            continue

        for file in files:
            if file.endswith(".py"):
                module_name = file[:-3]
                modules.add(module_name)
    return modules

# --- 2. Python 파일에서 import된 모듈 추출 ---
def extract_imports(py_file: Path):
    imports = set()
    with open(py_file, "r", encoding="utf-8") as f:
        try:
            node = ast.parse(f.read())
        except Exception:
            return imports  # parsing 실패 시 skip

    for n in ast.walk(node):
        if isinstance(n, ast.Import):
            for alias in n.names:
                imports.add(alias.name.split(".")[0])
        elif isinstance(n, ast.ImportFrom):
            if n.module:
                imports.add(n.module.split(".")[0])
    return imports

# --- 3. pip 설치 가능한지 확인 ---
def is_pip_package(package):
    try:
        subprocess.check_output(
            [sys.executable, "-m", "pip", "show", package],
            stderr=subprocess.DEVNULL
        )
        return True
    except subprocess.CalledProcessError:
        return False

# --- 4. pip 패키지 버전 가져오기 ---
def get_installed_version(package):
    try:
        output = subprocess.check_output(
            [sys.executable, "-m", "pip", "show", package],
            stderr=subprocess.DEVNULL
        ).decode()
        for line in output.splitlines():
            if line.startswith("Version:"):
                return line.split("Version:")[1].strip()
    except:
        return None
    return None


def main():
    project_modules = collect_project_modules()
    found_imports = set()

    # 모든 Python 파일 탐색
    for root, _, files in os.walk(BASE_DIR):
        depth = len(Path(root).relative_to(BASE_DIR).parts)
        if depth > MAX_DEPTH:
            continue

        for file in files:
            if file.endswith(".py"):
                py_path = Path(root) / file
                found_imports |= extract_imports(py_path)

    # --- 표준 라이브러리 제외 ---
    if stdlib_list:
        stdlibs = set(stdlib_list())
    else:
        stdlibs = set([
            "__future__", "abc", "argparse", "asyncio", "base64", "binascii",
            "builtins", "collections", "contextlib", "copy", "datetime", "functools",
            "hashlib", "heapq", "io", "itertools", "json", "logging", "math",
            "os", "pathlib", "re", "shutil", "statistics", "string", "subprocess",
            "sys", "tempfile", "threading", "time", "types", "typing", "uuid", "warnings",
        ])

    # custom 모듈과 표준 라이브러리 제거
    candidate_libs = found_imports - project_modules - stdlibs

    # --- pip 설치 가능한 모듈만 필터링 ---
    pip_libs = [lib for lib in candidate_libs if is_pip_package(lib)]

    # 버전 포함 requirements.txt 생성
    requirements = []
    for lib in sorted(pip_libs):
        ver = get_installed_version(lib)
        if ver:
            requirements.append(f"{lib}=={ver}")
        else:
            requirements.append(lib)

    # 파일 저장
    with open("requirements.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(requirements))

    print("requirements.txt 생성 완료!")
    print("\n=== 결과 ===")
    print("\n".join(requirements))


if __name__ == "__main__":
    main()
