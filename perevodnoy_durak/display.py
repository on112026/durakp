"""
Модуль display.py
=================
Красивый вывод игрового состояния в консоль.
"""

from __future__ import annotations

import os
from typing import List, TYPE_CHECKING, Tuple

if TYPE_CHECKING:
    from .cards import Card, Suit
    from .game_state import GamePhase, GameState
    from .player import Player


class GameDisplay:
    """
    Класс для отображения игрового состояния.
    
    Создаёт красивый текстовый интерфейс в консоли.
    """

    # ANSI цвета для терминала
    RED = '\033[91m'
    BLACK = '\033[90m'
    GREEN = '\033[92m'
    YELLOW = '\033[93m'
    BLUE = '\033[94m'
    MAGENTA = '\033[95m'
    CYAN = '\033[96m'
    BOLD = '\033[1m'
    RESET = '\033[0m'

    def __init__(self, use_colors: bool = True):
        """
        Инициализирует дисплей.
        
        Args:
            use_colors: Использовать ли цвета в выводе
        """
        self.use_colors = use_colors and os.name != 'nt'  # Отключаем на Windows

    def _color(self, text: str, color: str) -> str:
        """Применяет цвет к тексту."""
        if not self.use_colors:
            return text
        return f"{color}{text}{self.RESET}"

    def _card_str(self, card: Card) -> str:
        """
        Форматирует карту с цветом масти.
        
        Args:
            card: Карта
            
        Returns:
            Строковое представление с цветом
        """
        color = self.RED if card.suit.color == "red" else self.BLACK
        return self._color(str(card), color)

    def clear_screen(self) -> None:
        """Очищает экран консоли."""
        os.system('cls' if os.name == 'nt' else 'clear')

    def show_game_header(self, game_state: GameState) -> None:
        """
        Показывает заголовок игры.
        
        Args:
            game_state: Текущее состояние игры
        """
        print("\n" + "=" * 60)
        print(self._color("  ПЕРЕВОДНОЙ ДУРАК", self.BOLD + self.MAGENTA))
        print("=" * 60)
        
        # Информация о колоде и козыре
        trump_str = str(game_state.trump) if game_state.trump else "?"
        trump_card = game_state.deck.trump_card if game_state.deck else None
        
        print(f"  Козырь: {self._color(trump_str, self.BOLD + self.YELLOW)}", end="")
        if trump_card:
            print(f" (верхняя карта: {self._card_str(trump_card)})", end="")
        print()
        
        if game_state.deck:
            deck_count = game_state.deck.cards_remaining
            print(f"  Карт в колоде: {self._color(str(deck_count), self.CYAN)}")
        
        print("=" * 60)

    def show_players(self, game_state: GameState, highlight: str = "") -> None:
        """
        Показывает информацию об игроках.
        
        Args:
            game_state: Текущее состояние игры
            highlight: Имя игрока для подсветки
        """
        print("\n" + "-" * 60)
        print(self._color("  ИГРОКИ:", self.BOLD))
        print("-" * 60)
        
        for i, player in enumerate(game_state.players):
            # Индикаторы роли
            role_markers = []
            if player == game_state.attacker:
                role_markers.append(self._color("[АТАКУЮЩИЙ]", self.RED))
            if player == game_state.defender:
                role_markers.append(self._color("[ЗАЩИТНИК]", self.BLUE))
            
            # Статус
            status = ""
            if player.is_out:
                status = self._color(" [ВЫШЕЛ]", self.GREEN)
            elif player.is_human:
                status = self._color(" [ВЫ]", self.CYAN)
            
            name_str = player.name
            if player.name == highlight:
                name_str = self._color(f">>> {name_str} <<<", self.BOLD + self.YELLOW)
            
            # Карты
            if player.is_out:
                cards_str = "(вышел из игры)"
            elif player.is_human:
                # Показываем карты человека
                cards_str = ", ".join(self._card_str(c) for c in player.hand)
            else:
                # У AI скрываем карты
                cards_str = self._color(f"♠ ? ({len(player.hand)} карт)", self.BLACK)
            
            print(f"  {i+1}. {name_str}{status}")
            if role_markers:
                print(f"     {' '.join(role_markers)}")
            print(f"     {cards_str}")
        
        print("-" * 60)

    def show_table(self, game_state: GameState) -> None:
        """
        Показывает карты на столе.
        
        Args:
            game_state: Текущее состояние игры
        """
        print("\n" + "-" * 60)
        print(self._color("  СТОЛ:", self.BOLD))
        print("-" * 60)
        
        if not game_state.attacking_cards and not game_state.beaten_pairs:
            print("  (пусто)")
        else:
            # Отображаем отбитые пары
            if game_state.beaten_pairs:
                print(f"  {self._color('Отбитые:', self.GREEN)}")
                for attack, cover in game_state.beaten_pairs:
                    print(f"    {self._card_str(attack)} "
                          f"{self._color('побита', self.BLACK)} "
                          f"{self._card_str(cover)}")
            
            # Отображаем атакующие карты
            if game_state.attacking_cards:
                print(f"  {self._color('Атакуют:', self.RED)}")
                for card in game_state.attacking_cards:
                    print(f"    {self._card_str(card)} "
                          f"{self._color('(не отбита)', self.YELLOW)}")
            
            # Доступные ранги для подкидывания
            if game_state.available_ranks:
                ranks_str = ", ".join(str(r) for r in sorted(game_state.available_ranks))
                print(f"  {self._color('Доступные ранги:', self.CYAN)} {ranks_str}")
        
        print("-" * 60)

    def show_phase(self, game_state: GameState) -> None:
        """
        Показывает текущую фазу игры.
        
        Args:
            game_state: Текущее состояние игры
        """
        phase_names = {
            "waiting_for_attack": "Ожидание атаки",
            "attack_in_progress": "Атака в процессе",
            "transfer_possible": "Возможен перевод",
            "beating_phase": "Отбивание",
            "adding_phase": "Подкидывание",
            "round_end": "Конец кона",
            "game_over": "Игра окончена"
        }
        
        phase_name = phase_names.get(game_state.current_phase.value, 
                                      game_state.current_phase.value)
        
        print(f"\n  Текущая фаза: {self._color(phase_name, self.BOLD + self.MAGENTA)}")
        
        if game_state.current_phase.value == "waiting_for_attack":
            if game_state.attacker:
                print(f"  Ожидается атака от: {self._color(game_state.attacker.name, self.YELLOW)}")
        
        elif game_state.current_phase.value in ["beating_phase", "adding_phase"]:
            if game_state.defender:
                print(f"  Защитник: {self._color(game_state.defender.name, self.BLUE)}")

    def show_human_hand(self, player: Player) -> None:
        """
        Показывает руку человека-игрока.
        
        Args:
            player: Игрок-человек
        """
        print("\n" + "-" * 60)
        print(self._color(f"  ВАША РУКА ({player.name}):", self.BOLD))
        print("-" * 60)
        
        for i, card in enumerate(player.hand):
            card_str = self._card_str(card)
            # Отмечаем козыри
            marker = ""
            # У нас нет прямого доступа к trump здесь, но можно добавить
            print(f"  [{i:2}] {card_str}{marker}")
        
        print("-" * 60)

    def show_action_menu(self, game_state: GameState, player: Player) -> List[str]:
        """
        Показывает меню доступных действий.
        
        Args:
            game_state: Текущее состояние игры
            player: Текущий игрок
            
        Returns:
            Список доступных действий
        """
        actions = []
        
        print("\n" + "-" * 60)
        print(self._color("  ДОСТУПНЫЕ ДЕЙСТВИЯ:", self.BOLD))
        print("-" * 60)
        
        phase = game_state.current_phase.value
        
        if phase == "waiting_for_attack" and player == game_state.attacker:
            actions = ["attack", "exit"]
            print("  1. Атаковать (введите номера карт через пробел)")
            print("  0. Выйти из игры")
        
        elif phase == "transfer_possible" and player == game_state.defender:
            actions = ["transfer", "defend"]
            print("  1. Перевести атаку")
            print("  2. Отбиваться")
        
        elif phase == "beating_phase" and player == game_state.defender:
            actions = ["beat", "take"]
            print("  1. Отбить карту")
            print("  2. Взять карты")
        
        elif phase == "adding_phase" and player != game_state.defender:
            actions = ["add", "pass"]
            print("  1. Подкинуть карты")
            print("  2. Пас (не подкидывать)")
        
        print("-" * 60)
        
        return actions

    def show_message(self, message: str, msg_type: str = "info") -> None:
        """
        Показывает сообщение.
        
        Args:
            message: Текст сообщения
            msg_type: Тип сообщения (info, error, success, warning)
        """
        colors = {
            "info": self.BLUE,
            "error": self.RED,
            "success": self.GREEN,
            "warning": self.YELLOW
        }
        color = colors.get(msg_type, self.RESET)
        
        print(f"\n  {self._color(message, color)}")

    def show_game_over(self, loser: Player) -> None:
        """
        Показывает экран окончания игры.
        
        Args:
            loser: Проигравший (дурак)
        """
        print("\n" + "=" * 60)
        print(self._color("  ИГРА ОКОНЧЕНА!", self.BOLD + self.RED))
        print("=" * 60)
        
        if loser:
            print(f"\n  {self._color(loser.name, self.BOLD + self.YELLOW)} "
                  f"{self._color('— ДУРАК!', self.BOLD + self.RED)}")
        
        print("\n  Результаты:")
        print("-" * 60)
        
        # Все вышли, кроме последнего
        # Можно добавить подсчёт очков или просто порядок выхода
        
        print("=" * 60)

    def show_transfer_chain(self, game_state: GameState) -> None:
        """
        Показывает цепочку переводов.
        
        Args:
            game_state: Текущее состояние игры
        """
        if game_state._current_transfer_chain:
            print("\n  Цепочка переводов:")
            for i, p in enumerate(game_state._current_transfer_chain):
                arrow = " → " if i < len(game_state._current_transfer_chain) - 1 else ""
                print(f"    {p.name}{arrow}", end="")
            print(f" → {game_state.defender.name}")

    def prompt_input(self, prompt: str) -> str:
        """
        Запрашивает ввод пользователя.
        
        Args:
            prompt: Подсказка
            
        Returns:
            Введённая строка
        """
        return input(f"\n  {self._color(prompt, self.BOLD)} ")

    def show_ai_thought(self, player_name: str, thought: str) -> None:
        """
        Показывает "размышления" AI.
        
        Args:
            player_name: Имя AI-игрока
            thought: Описание решения
        """
        print(f"\n  [{player_name}] думает: {self._color(thought, self.BLACK)}")

    def full_render(self, game_state: GameState, human_player: Player = None) -> None:
        """
        Полное обновление экрана.
        
        Args:
            game_state: Текущее состояние игры
            human_player: Игрок-человек (если есть)
        """
        self.clear_screen()
        self.show_game_header(game_state)
        self.show_phase(game_state)
        self.show_players(game_state)
        self.show_table(game_state)
        self.show_transfer_chain(game_state)
        
        if human_player and not human_player.is_out:
            self.show_human_hand(human_player)