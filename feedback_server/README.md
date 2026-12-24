# Приёмник сообщений о проблемах

Кнопка «Сообщить о проблеме» в программе отправляет сообщение сюда, а приёмник пересылает его автору
в закрытый чат Telegram. Обычному пользователю ставить это не нужно.

- Ключ бота лежит только на сервере, в файле `/etc/lohvizor-feedback/token`.
- Сообщения не хранятся, в журнале только номер и итог.
- С одного адреса: 3 сообщения за 10 минут и 10 в сутки, всего 200 в сутки. Сообщение до 3 МБ, снимок до 2 МБ.
- Повторы за час и заполненное поле-ловушка молча отбрасываются.

## Установка на Linux-сервер с Caddy

```bash
sudo useradd --system --no-create-home --shell /usr/sbin/nologin lohvizor-feedback
sudo install -d -o root -g lohvizor-feedback -m 0750 /opt/lohvizor-feedback /etc/lohvizor-feedback
sudo install -o root -g lohvizor-feedback -m 0640 receiver.py setup.py /opt/lohvizor-feedback/
sudo install -m 0644 lohvizor-feedback.service /etc/systemd/system/
sudo install -m 0644 lohvizor.caddy /etc/caddy/     # впиши в него свой адрес
echo 'import /etc/caddy/lohvizor.caddy' | sudo tee -a /etc/caddy/Caddyfile
sudo systemctl daemon-reload && sudo caddy validate --config /etc/caddy/Caddyfile && sudo systemctl reload caddy
sudo python3 /opt/lohvizor-feedback/setup.py         # спросит ключ бота, сам найдёт чат и запустит приёмник
```

Адрес приёмника вписывается в `RECEIVER` в `src/lohvizor/report.py`. Если там пусто или приёмник не отвечает,
программа предлагает открыть заявку на GitHub.
