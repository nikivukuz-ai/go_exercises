#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Выполнение команд на списке устройств по SSH.

Скрипт совместим с Python 3.5.3 и использует только стандартную библиотеку.
Файл ip-address должен содержать IP-адреса/имена устройств по одному в строке.
Файл command должен содержать команды, которые нужно выполнить на каждом устройстве.
"""

from __future__ import print_function

import os
import pty
import select
import subprocess
import sys
import time


LOGIN = 'admin'
PASSWORD = '12345678'
IP_FILE = 'ip-address'
COMMAND_FILE = 'command'
SSH_TIMEOUT = 60


class SSHError(Exception):
    """Ошибка выполнения SSH-команды."""


def read_non_empty_lines(path):
    """Считать непустые строки из файла, игнорируя строки-комментарии."""
    lines = []
    with open(path, 'r') as source:
        for raw_line in source:
            line = raw_line.strip()
            if line and not line.startswith('#'):
                lines.append(line)
    return lines


def read_commands(path):
    """Считать команды из файла как единый сценарий для удаленной оболочки."""
    with open(path, 'r') as source:
        commands = source.read().strip()
    if not commands:
        raise SSHError('Файл {0} не содержит команд.'.format(path))
    return commands + '\nexit\n'


def run_ssh_commands(host, commands):
    """Подключиться к устройству по SSH и выполнить команды."""
    ssh_command = [
        'ssh',
        '-tt',
        '-o', 'StrictHostKeyChecking=no',
        '-o', 'UserKnownHostsFile=/dev/null',
        '-o', 'PreferredAuthentications=password,keyboard-interactive',
        '-o', 'PubkeyAuthentication=no',
        '{0}@{1}'.format(LOGIN, host),
    ]

    master_fd, slave_fd = pty.openpty()
    process = subprocess.Popen(
        ssh_command,
        stdin=slave_fd,
        stdout=slave_fd,
        stderr=slave_fd,
        close_fds=True,
    )
    os.close(slave_fd)

    output_parts = []
    commands_sent = False
    password_sent = False
    deadline = time.time() + SSH_TIMEOUT

    while True:
        if process.poll() is not None:
            break
        if time.time() > deadline:
            process.terminate()
            raise SSHError('Тайм-аут подключения к {0}.'.format(host))

        ready, _, _ = select.select([master_fd], [], [], 1)
        if not ready:
            continue

        data = os.read(master_fd, 4096)
        if not data:
            break

        text = data.decode('utf-8', 'replace')
        output_parts.append(text)
        sys.stdout.write(text)
        sys.stdout.flush()

        lowered = text.lower()
        if not password_sent and 'password' in lowered:
            os.write(master_fd, (PASSWORD + '\n').encode('utf-8'))
            password_sent = True
            print('\n[INFO] Пароль отправлен для устройства {0}.'.format(host))
            continue

        if password_sent and not commands_sent:
            os.write(master_fd, commands.encode('utf-8'))
            commands_sent = True
            print('[INFO] Команды отправлены на устройство {0}.'.format(host))

    os.close(master_fd)
    return_code = process.wait()
    output = ''.join(output_parts)
    if return_code != 0:
        raise SSHError('SSH завершился с кодом {0} для {1}.'.format(return_code, host))
    return output


def main():
    print('=== Запуск SSH-скрипта ===')
    print('[INFO] Читаю список устройств из файла: {0}'.format(IP_FILE))
    hosts = read_non_empty_lines(IP_FILE)
    print('[INFO] Найдено устройств: {0}'.format(len(hosts)))

    print('[INFO] Читаю команды из файла: {0}'.format(COMMAND_FILE))
    commands = read_commands(COMMAND_FILE)

    successful = 0
    failed = 0

    for index, host in enumerate(hosts, 1):
        print('\n=== Устройство {0}/{1}: {2} ==='.format(index, len(hosts), host))
        print('[INFO] Подключаюсь по SSH как пользователь {0}...'.format(LOGIN))
        try:
            run_ssh_commands(host, commands)
        except (OSError, SSHError) as error:
            failed += 1
            print('[ERROR] Ошибка при работе с {0}: {1}'.format(host, error))
        else:
            successful += 1
            print('[OK] Команды успешно выполнены на устройстве {0}.'.format(host))

    print('\n=== Итог ===')
    print('[OK] Успешно: {0}'.format(successful))
    print('[ERROR] С ошибками: {0}'.format(failed))
    if failed:
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
