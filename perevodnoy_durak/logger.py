"""
Модуль logger.py
================
Система логирования игровых событий в файл.
"""

from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, List, Optional

if TYPE_CHECKING:
    from .cards import Card, Suit
    from .player import Player


class GameLogger:
    """
    Логгер для записи всех игровых событий.
    
    Создаёт отдельный файл для каждой игры с временными метками в имени файла.
    Формат имени: logs/game_YYYY-MM-DD_HH-MM-SS.txt
    """

    def __init__(self, log_file: str = None):
        """
        Инициализирует логгер.
        
        Args:
            log_file: Имя файла для логирования (если None, генерируется автоматически)
        """
        # Генерируем имя файла с датой и временем
        if log_file is None:
            timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
            self.log_file = f"logs/game_{timestamp}.txt"
        else:
            self.log_file = log_file
        
        self._ensure_file_exists()
        self._start_session()

    def _ensure_file_exists(self) -> None:
        """Создаёт файл лога и директорию, если они не существуют."""
        # Создаём директорию logs/ если её нет
        log_dir = os.path.dirname(self.log_file)
        if log_dir and not os.path.exists(log_dir):
            os.makedirs(log_dir, exist_ok=True)
        
        if not os.path.exists(self.log_file):
            Path(self.log_file).touch()

    def _start_session(self) -> None:
        """Записывает заголовок начала новой игровой сессии."""
        self._write(f"ИГРОВАЯ СЕССИЯ: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        self._write("-" * 40)

    def _write(self, message: str) -> None:
        """
        Записывает сообщение в лог с временной меткой.
        
        Args:
            message: Сообщение для записи
        """
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with open(self.log_file, "a", encoding="utf-8") as f:
            f.write(f"[{timestamp}] {message}\n")

    def game_started(self, num_players: int, player_names: List[str]) -> None:
        """
        Логирует начало игры.
        
        Args:
            num_players: Количество игроков
            player_names: Имена игроков
        """
        self._write(f"ИГРА НАЧАТА: {num_players} игроков")
        self._write(f"  Игроки: {', '.join(player_names)}")

    def cards_dealt(self, player_name: str, cards: List[Card], hand_number: int) -> None:
        """
        Логирует раздачу карт игроку.
        
        Args:
            player_name: Имя игрока
            cards: Список розданных карт
            hand_number: Номер руки (0-индексированный)
        """
        cards_str = ", ".join(str(c) for c in cards)
        self._write(f"РАЗДАЧА [{hand_number}]: {player_name} получил [{cards_str}]")

    def trump_set(self, trump: Suit, card: Card) -> None:
        """
        Логирует установку козыря.
        
        Args:
            trump: Козырная масть
            card: Карта-козырь (верхняя в колоде)
        """
        self._write(f"КОЗЫРЬ: {trump.name_ru} ({trump.symbol}) - карта {card}")

    def first_attacker_determined(self, player_name: str, reason: str) -> None:
        """
        Логирует определение первого атакующего.
        
        Args:
            player_name: Имя первого атакующего
            reason: Причина (какая карта или "жребий")
        """
        self._write(f"ПЕРВЫЙ ХОД: {player_name} ({reason})")

    def phase_changed(self, old_phase: str, new_phase: str) -> None:
        """
        Логирует смену фазы игры.
        
        Args:
            old_phase: Предыдущая фаза
            new_phase: Новая фаза
        """
        self._write(f"ФАЗА: {old_phase} → {new_phase}")

    def attack(self, player_name: str, cards: List[Card]) -> None:
        """
        Логирует атаку.
        
        Args:
            player_name: Имя атакующего
            cards: Карты атаки
        """
        cards_str = ", ".join(str(c) for c in cards)
        rank = cards[0].rank if cards else "?"
        self._write(f"АТАКА: {player_name} кладёт [{cards_str}] (ранг: {rank})")

    def transfer(self, player_name: str, card: Card, to_player: str) -> None:
        """
        Логирует перевод атаки.
        
        Args:
            player_name: Кто переводит
            card: Карта перевода
            to_player: Кому переводит
        """
        self._write(f"ПЕРЕВОД: {player_name} → {to_player} картой {card}")

    def transfer_declined(self, player_name: str, reason: str) -> None:
        """
        Логирует отказ от перевода.
        
        Args:
            player_name: Кто отказался
            reason: Причина отказа
        """
        self._write(f"ОТКАЗ ОТ ПЕРЕВОДА: {player_name} ({reason})")

    def beat(self, player_name: str, attacking: Card, covering: Card) -> None:
        """
        Логирует отбивание карты.
        
        Args:
            player_name: Имя защитника
            attacking: Отбиваемая карта
            covering: Покрывающая карта
        """
        self._write(f"ОТБИТО: {player_name} покрывает {attacking} картой {covering}")

    def take_cards(self, player_name: str, cards: List[Card]) -> None:
        """
        Логирует взятие карт защитником.
        
        Args:
            player_name: Имя защитника
            cards: Взятые карты
        """
        cards_str = ", ".join(str(c) for c in cards)
        self._write(f"ВЗЯТИЕ: {player_name} забирает [{cards_str}]")

    def add_cards(self, player_name: str, cards: List[Card]) -> None:
        """
        Логирует подкидывание карт.
        
        Args:
            player_name: Кто подкидывает
            cards: Подкинутые карты
        """
        cards_str = ", ".join(str(c) for c in cards)
        self._write(f"ПОДКИДЫВАНИЕ: {player_name} подкидывает [{cards_str}]")

    def draw_cards(self, player_name: str, cards: List[Card], cards_count: int) -> None:
        """
        Логирует добор карт из колоды.
        
        Args:
            player_name: Имя игрока
            cards: Взятые карты
            cards_count: Сколько карт было взято
        """
        if cards:
            cards_str = ", ".join(str(c) for c in cards)
            self._write(f"ДОБОР: {player_name} берёт {cards_count} карт [{cards_str}]")
        else:
            self._write(f"ДОБОР: {player_name} не берёт карт (колода пуста)")

    def hand_state(self, player_name: str, cards: List[Card], card_count: int) -> None:
        """
        Логирует текущее состояние руки игрока.
        
        Args:
            player_name: Имя игрока
            cards: Карты в руке
            card_count: Количество карт
        """
        cards_str = ", ".join(str(c) for c in cards) if cards else "пусто"
        self._write(f"РУКА [{player_name}]: {card_count} карт [{cards_str}]")

    def table_state(self, attacking: List[Card], beaten: List[tuple], available_ranks: set) -> None:
        """
        Логирует текущее состояние стола.
        
        Args:
            attacking: Атакующие (неотбитые) карты
            beaten: Отбитые пары (атака, покрытие)
            available_ranks: Доступные ранги для подкидывания
        """
        attacking_str = ", ".join(str(c) for c in attacking) if attacking else "нет"
        beaten_str = ", ".join(f"{a}/{c}" for a, c in beaten) if beaten else "нет"
        ranks_str = ", ".join(str(r) for r in sorted(available_ranks)) if available_ranks else "нет"
        
        self._write(f"СТОЛ: Атакуют [{attacking_str}] | Отбиты [{beaten_str}]")
        self._write(f"      Доступные ранги: [{ranks_str}]")

    def deck_state(self, cards_remaining: int, trump: Optional[Suit]) -> None:
        """
        Логирует состояние колоды.
        
        Args:
            cards_remaining: Оставшиеся карты
            trump: Козырь
        """
        trump_str = f", козырь: {trump.name_ru}" if trump else ""
        self._write(f"КОЛОДА: {cards_remaining} карт{trump_str}")

    def validation_failed(self, player_name: str, action: str, reason: str) -> None:
        """
        Логирует неудачную попытку действия.
        
        Args:
            player_name: Имя игрока
            action: Попытавшееся действие
            reason: Причина отказа
        """
        self._write(f"ОШИБКА ВАЛИДАЦИИ: {player_name} пытался '{action}' - {reason}")

    def defender_decision(self, player_name: str, decision: str, details: str = "") -> None:
        """
        Логирует решение защитника.
        
        Args:
            player_name: Имя защитника
            decision: Принятое решение
            details: Дополнительные детали
        """
        details_str = f" ({details})" if details else ""
        self._write(f"РЕШЕНИЕ ЗАЩИТНИКА: {player_name} - {decision}{details_str}")

    def round_end(self, success: bool, defender_name: str) -> None:
        """
        Логирует конец кона.
        
        Args:
            success: Успешно ли отбился защитник
            defender_name: Имя защитника
        """
        result = "успешно отбился" if success else "взял карты"
        self._write(f"КОН КОНЧИЛСЯ: {defender_name} {result}")

    def next_attacker(self, player_name: str, reason: str) -> None:
        """
        Логирует смену атакующего.
        
        Args:
            player_name: Новый атакующий
            reason: Причина смены
        """
        self._write(f"СЛЕДУЮЩИЙ АТАКУЮЩИЙ: {player_name} ({reason})")

    def player_out(self, player_name: str, reason: str) -> None:
        """
        Логирует выход игрока из игры (закончились карты).
        
        Args:
            player_name: Имя вышедшего игрока
            reason: Причина выхода
        """
        self._write(f"ИГРОК ВЫШЕЛ: {player_name} ({reason})")

    def game_over(self, loser_name: str) -> None:
        """
        Логирует конец игры.
        
        Args:
            loser_name: Имя проигравшего (дурака)
        """
        self._write("-" * 40)
        self._write(f"ИГРА ОКОНЧЕНА: {loser_name} - ДУРАК!")
        self._write("-" * 40)
        self._write(f"Лог сохранён в файл: {os.path.abspath(self.log_file)}")
        self._write("")

    def ai_thinking(self, player_name: str, thought: str) -> None:
        """
        Логирует "размышления" AI.
        
        Args:
            player_name: Имя AI-игрока
            thought: Описание логики принятия решения
        """
        self._write(f"AI [{player_name}]: {thought}")

    def error(self, message: str, exception: Optional[Exception] = None) -> None:
        """
        Логирует ошибку.
        
        Args:
            message: Сообщение об ошибке
            exception: Исключение, если есть
        """
        if exception:
            self._write(f"ОШИБКА: {message} - {type(exception).__name__}: {exception}")
        else:
            self._write(f"ОШИБКА: {message}")

    def debug(self, message: str) -> None:
        """
        Логирует отладочное сообщение.
        
        Args:
            message: Отладочное сообщение
        """
        self._write(f"DEBUG: {message}")

    def log_final_state(self, players: List[Player]) -> None:
        """
        Логирует финальное состояние всех игроков.
        
        Args:
            players: Список всех игроков
        """
        self._write("-" * 40)
        self._write("ФИНАЛЬНОЕ СОСТОЯНИЕ:")
        for player in players:
            status = "ВЫШЕЛ" if player.is_out else f"{len(player.hand)} карт"
            cards_str = ", ".join(str(c) for c in player.hand) if player.hand else "пусто"
            self._write(f"  {player.name}: {status} [{cards_str}]")
        self._write("-" * 40)