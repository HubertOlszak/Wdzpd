"""Serwer aplikacji w obrazie produkcyjnym. Gunicorn sam wczytuje ten plik."""

wsgi_app = "config.wsgi"
bind = "0.0.0.0:8000"

# Do 8 zapytań naraz. Więcej nie zmieści się w pamięci małego serwera, bo sprawdzenie
# jednego hasła (Argon2) zajmuje na chwilę 100 MB.
workers = 2
threads = 4

# Domyślny katalog /tmp bywa w kontenerze na dysku, co potrafi zawiesić proces.
worker_tmp_dir = "/dev/shm"

# Gniazdo dla narzędzia `gunicornc`, którego nie używamy. Powstaje w katalogu domowym,
# a użytkownik w obrazie go nie ma, więc przy starcie był błąd w logach.
control_socket_disable = True
