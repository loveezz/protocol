"""Создаём локальный проект без импорта моделей и подключения к PostgreSQL."""

import argparse
import sys
from pathlib import Path

TEMPLATES = Path(__file__).with_name("starter")


def initialize(destination: Path, empty: bool = False) -> Path:
    """Подготавливаем весь набор файлов до записи, сохраняя настройки пользователя."""
    root = destination.expanduser().resolve()
    if (sys.prefix != sys.base_prefix and root.is_relative_to(Path(sys.prefix).resolve())) or (root / "pyvenv.cfg").exists():
        raise ValueError("Создайте проект рядом с виртуальным окружением, вне его каталога.")

    files = {}
    for source in sorted(TEMPLATES.rglob("*.tmpl")):
        relative = source.relative_to(TEMPLATES).with_suffix("")
        if relative.parts[0] == "example":
            continue
        target = root / relative
        if target.name in {".env", ".gitignore"} and target.is_file():
            continue
        content = source.read_text(encoding="utf-8")
        example = TEMPLATES / "example" / source.name
        if not empty and example.is_file():
            content = content.rstrip() + "\n\n\n" + example.read_text(encoding="utf-8")
        files[target] = content

    conflicts = [str(path.relative_to(root)) for path in files if path.exists() or path.is_symlink()]
    if conflicts:
        raise FileExistsError("Уже существуют файлы: " + ", ".join(conflicts) + ". Выберите новую папку.")
    migrations = root / "migrations"
    if migrations.exists() or migrations.is_symlink():
        raise FileExistsError("В проекте уже есть migrations. Выберите новую папку.")

    for path, content in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("x", encoding="utf-8") as output:
            output.write(content)
    (migrations / "versions").mkdir(exist_ok=True)
    return root


def main():
    parser = argparse.ArgumentParser(prog="protocol", description="Шаблон FastAPI и PostgreSQL")
    commands = parser.add_subparsers(dest="command", required=True)
    init = commands.add_parser("init", help="Создать редактируемые файлы проекта")
    init.add_argument("directory", nargs="?", type=Path, default=Path.cwd(), help="Папка нового проекта")
    init.add_argument("--empty", action="store_true", help="Начать без таблиц и обработчика /orders")
    start = commands.add_parser("start", help="Запустить main.py из текущего каталога")
    start.add_argument("--reload", action="store_true", help="Перезапускать сервер при изменении кода")
    args = parser.parse_args()
    if args.command == "init":
        try:
            root = initialize(args.directory, args.empty)
        except (ValueError, OSError) as exc:
            parser.error(str(exc))
        print(f"Проект создан в {root}")
        print("Проверьте DATABASE_URL в .env и запустите python main.py из папки проекта.")
        return

    if not Path("main.py").is_file():
        parser.error("В текущей папке нет main.py. Перейдите в папку проекта или выполните protocol init.")
    import uvicorn

    uvicorn.run("main:app", app_dir=str(Path.cwd()), host="127.0.0.1", port=8000, reload=args.reload)
