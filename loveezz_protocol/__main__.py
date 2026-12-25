from .cli import main  # Поддерживаем запуск через python -m loveezz_protocol.

if __name__ == "__main__":  # Передаём команды тому же обработчику, что и protocol.
    main()  # Читаем аргументы командной строки.
