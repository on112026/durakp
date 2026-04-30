"""
Модуль main.py
==============
Точка входа для игры "Переводной дурак".
Запускает игровой цикл с поддержкой человека и AI.
"""

from __future__ import annotations

import sys
import time
from typing import List, Optional

from .cards import Card, DeckType, Rank
from .display import GameDisplay
from .game_state import GamePhase, GameState
from .player import AIPlayer, HumanPlayer, Player


class GameController:
    """
    Контроллер игрового процесса.
    
    Управляет основным игровым циклом, обрабатывает ввод/вывод,
    координирует действия AI и человека.
    """

    def __init__(self, num_players: int = 2, human_player: bool = True, 
                 deck_type: DeckType = DeckType.DECK_24):
        """
        Инициализирует контроллер.
        
        Args:
            num_players: Количество игроков (2-4 для колоды 24, 2-6 для колод 36 и 52)
            human_player: Есть ли человек среди игроков
            deck_type: Тип колоды (DECK_24, DECK_36, DECK_52)
        """
        # Создаём имена игроков
        player_names = [f"Игрок {i+1}" for i in range(num_players)]
        
        # Создаём игровое состояние с выбранным типом колоды
        self.game_state = GameState(
            player_names, 
            human_player_index=0 if human_player else -1,
            deck_type=deck_type
        )
        self.display = GameDisplay()
        
        # Находим человека (если есть)
        self.human = None
        for player in self.game_state.players:
            if player.is_human:
                self.human = player
                break

    def run(self) -> None:
        """Запускает основной игровой цикл."""
        self.display.show_game_header(self.game_state)
        
        try:
            while not self.game_state.is_game_over():
                self._process_turn()
                time.sleep(0.5)  # Небольшая пауза для читаемости
            
            # Игра окончена
            self._show_game_over()
            
        except KeyboardInterrupt:
            print("\n\nИгра прервана пользователем.")
            sys.exit(0)

    def _process_turn(self) -> None:
        """Обрабатывает один игровой ход."""
        # Обновляем экран
        self.display.full_render(self.game_state, self.human)
        
        phase = self.game_state.current_phase
        
        if phase == GamePhase.WAITING_FOR_ATTACK:
            self._process_attack_phase()
        
        elif phase == GamePhase.ATTACK_IN_PROGRESS:
            self._process_transfer_check()
        
        elif phase == GamePhase.TRANSFER_POSSIBLE:
            self._process_transfer_phase()
        
        elif phase == GamePhase.BEATING_PHASE:
            self._process_beating_phase()
        
        elif phase == GamePhase.ADDING_PHASE:
            self._process_adding_phase()
        
        elif phase == GamePhase.ROUND_END:
            self._process_round_end()

    def _process_attack_phase(self) -> None:
        """Обрабатывает фазу атаки."""
        attacker = self.game_state.attacker
        
        if attacker.is_human:
            self._human_attack(attacker)
        else:
            self._ai_attack(attacker)

    def _human_attack(self, player: HumanPlayer) -> None:
        """Человек делает атаку."""
        print(f"\n>>> ВАША АТАКА ({player.name}) <<<")
        print(f"Ваша рука: ", end="")
        for i, card in enumerate(player.hand):
            marker = ""
            if card.suit == self.game_state.trump:
                marker = "♠"
            print(f"[{i}:{card}{marker}] ", end="")
        print()
        
        while True:
            try:
                user_input = input("\nВведите номера карт для атаки (через пробел): ").strip()
                
                if not user_input:
                    print("Нужно выбрать хотя бы одну карту.")
                    continue
                
                indices = [int(x) for x in user_input.split()]
                cards = [player.hand[i] for i in indices]
                
                # Проверяем, что карты одного ранга
                ranks = {c.rank for c in cards}
                if len(ranks) != 1:
                    print("Все карты должны быть одного достоинства!")
                    continue
                
                # Выполняем атаку
                if self.game_state.make_attack(cards):
                    return
                else:
                    print("Не удалось выполнить атаку. Попробуйте снова.")
                    
            except (ValueError, IndexError) as e:
                print(f"Ошибка ввода: {e}")

    def _ai_attack(self, player: AIPlayer) -> None:
        """AI делает атаку."""
        print(f"\n>>> АТАКА: {player.name} <<<")
        
        # Получаем решение AI
        cards = player.get_action(self.game_state, 'attack')
        
        if cards:
            print(f"{player.name} атакует картами: {', '.join(str(c) for c in cards)}")
            time.sleep(1)
            self.game_state.make_attack(cards)
        else:
            # Не должно произойти, но на всякий случай
            print(f"{player.name} пропускает ход (нечем атаковать)")

    def _process_transfer_check(self) -> None:
        """Проверяет, возможен ли перевод."""
        defender = self.game_state.defender
        
        if not defender:
            self.game_state.decline_transfer()
            return
        
        # Проверяем, может ли защитник перевести
        attack_rank = self.game_state.attacking_cards[0].rank if self.game_state.attacking_cards else None
        
        if attack_rank:
            same_rank = defender.has_rank(attack_rank)
            can_transfer = len(same_rank) > 0
            
            # Проверяем, может ли следующий принять
            next_player = self.game_state.get_next_active_player(defender)
            if next_player:
                future_count = len(self.game_state.attacking_cards) + 1
                if len(next_player.hand) < future_count:
                    can_transfer = False
            
            if can_transfer:
                # Переходим к фазе перевода
                self.game_state._set_phase(GamePhase.TRANSFER_POSSIBLE)
                return
        
        # Невозможно перевести - сразу к отбиванию
        self.game_state.decline_transfer()

    def _process_transfer_phase(self) -> None:
        """Обрабатывает фазу перевода."""
        defender = self.game_state.defender
        
        if defender.is_human:
            self._human_transfer(defender)
        else:
            self._ai_transfer(defender)

    def _human_transfer(self, player: HumanPlayer) -> None:
        """Человек решает, переводить ли атаку."""
        print(f"\n>>> ВАМ ПЕРЕВЕЛИ АТАКУ ({player.name}) <<<")
        print(f"Атакующие карты: {self.game_state.attacking_cards}")
        
        attack_rank = self.game_state.attacking_cards[0].rank
        same_rank = player.has_rank(attack_rank)
        
        if same_rank:
            print(f"\nУ вас есть карты для перевода (ранг {attack_rank}):")
            for i, card in enumerate(same_rank):
                print(f"  [{i}] {card}")
            
            print(f"\n1. Перевести атаку")
            print(f"2. Отбиваться")
            
            choice = input("\nВаш выбор (1-2): ").strip()
            
            if choice == "1":
                # Выбираем карту для перевода
                while True:
                    try:
                        idx = int(input(f"Выберите карту (0-{len(same_rank)-1}): "))
                        if 0 <= idx < len(same_rank):
                            card = same_rank[idx]
                            if self.game_state.attempt_transfer(card):
                                return
                        print("Неверный выбор.")
                    except ValueError:
                        print("Введите число.")
        
        # Отбиваемся
        print("\nВы решили отбиваться.")
        self.game_state.decline_transfer()

    def _ai_transfer(self, player: AIPlayer) -> None:
        """AI решает, переводить ли."""
        print(f"\n>>> {player.name} решает... <<<")
        
        # Получаем решение AI
        attack_rank = self.game_state.attacking_cards[0].rank if self.game_state.attacking_cards else None
        card = player.get_action(self.game_state, 'transfer', attack_rank=attack_rank)
        
        if card:
            print(f"{player.name} переводит атаку картой {card}!")
            time.sleep(1)
            if not self.game_state.attempt_transfer(card):
                # Валидация не прошла - принудительно отказываемся от перевода
                print(f"{player.name} не может перевести (валидация не пройдена).")
                self.game_state.decline_transfer()
        else:
            print(f"{player.name} решает отбиваться.")
            time.sleep(0.5)
            self.game_state.decline_transfer()

    def _process_beating_phase(self) -> None:
        """Обрабатывает фазу отбивания."""
        defender = self.game_state.defender
        
        if not defender or defender.is_out:
            # Защитник вышел - переходим к концу кона
            self.game_state.finish_defense()
            return
        
        # Проверяем, есть ли еще карты для отбивания
        if not self.game_state.attacking_cards:
            # Все карты отбиты - инициализируем подкидывание
            self._start_adding_phase()
            return
        
        if defender.is_human:
            self._human_defense(defender)
        else:
            self._ai_defense(defender)
        
        # Проверяем, не изменилась ли фаза после обработки защиты
        if self.game_state.current_phase != GamePhase.BEATING_PHASE:
            return

    def _start_adding_phase(self) -> None:
        """Инициализирует фазу подкидывания."""
        from .game_state import GamePhase
        
        # Проверяем, может ли кто-то подкинуть карты
        self.game_state.update_players_available_to_add()
        
        # Если некому подкидывать - сразу завершаем защиту
        if not self.game_state._players_available_to_add:
            self.game_state.finish_defense()
            return
        
        # Проверяем, есть ли у кого-то карты для подкидывания
        has_anyone_cards = False
        for player in self.game_state.players:
            if player.name in self.game_state._players_available_to_add:
                if self.game_state.can_player_add(player):
                    has_anyone_cards = True
                    break
        
        if not has_anyone_cards:
            # Никто не может подкинуть - завершаем защиту
            self.game_state.finish_defense()
            return
        
        # Инициализируем решения игроков
        self.game_state.reset_player_decisions()
        
        # Переходим в фазу подкидывания
        self.game_state._set_phase(GamePhase.ADDING_PHASE)

    def _human_defense(self, player: HumanPlayer) -> None:
        """Человек отбивается."""
        print(f"\n>>> ВАША ЗАЩИТА ({player.name}) <<<")
        
        while self.game_state.attacking_cards:
            print(f"\nАтакующие карты: {self.game_state.attacking_cards}")
            print(f"Ваша рука: ", end="")
            for i, card in enumerate(player.hand):
                marker = ""
                if card.suit == self.game_state.trump:
                    marker = "♠"
                print(f"[{i}:{card}{marker}] ", end="")
            print()
            
            print(f"\n1. Отбить карту")
            print(f"2. Взять все карты")
            
            choice = input("\nВаш выбор (1-2): ").strip()
            
            if choice == "2":
                self.game_state.take_cards()
                return
            
            # Отбиваем карту
            try:
                attack_idx = int(input(f"Номер атакующей карты (0-{len(self.game_state.attacking_cards)-1}): "))
                if not (0 <= attack_idx < len(self.game_state.attacking_cards)):
                    print("Неверный номер.")
                    continue
                
                attack_card = self.game_state.attacking_cards[attack_idx]
                
                # Показываем возможные покрытия
                possible = [c for c in player.hand if c.beats(attack_card, self.game_state.trump)]
                if not possible:
                    print(f"Нет карт, чтобы побить {attack_card}!")
                    continue
                
                print("Чем бить:")
                for i, card in enumerate(possible):
                    print(f"  [{i}] {card}")
                
                cover_idx = int(input(f"Выберите карту (0-{len(possible)-1}): "))
                if 0 <= cover_idx < len(possible):
                    cover_card = possible[cover_idx]
                    if self.game_state.make_defense(attack_card, cover_card):
                        # Проверяем, остались ли карты для отбивания
                        if not self.game_state.attacking_cards:
                            # Все отбиты - переходим к подкидыванию
                            return
                    else:
                        print("Не удалось отбить.")
                        
            except (ValueError, IndexError) as e:
                print(f"Ошибка ввода: {e}")

    def _ai_defense(self, player: AIPlayer) -> None:
        """AI отбивается."""
        print(f"\n>>> ЗАЩИТА: {player.name} <<<")
        
        # Проверяем, можем ли отбить все карты
        can_defend = True
        temp_hand = player.hand.copy()
        
        for attack_card in self.game_state.attacking_cards:
            candidates = [c for c in temp_hand if c.beats(attack_card, self.game_state.trump)]
            if not candidates:
                can_defend = False
                break
            # Убираем использованную карту
            min_card = min(candidates, key=lambda c: c.rank.value)
            temp_hand.remove(min_card)
        
        if not can_defend:
            print(f"{player.name} берёт карты (нечем отбиться)")
            time.sleep(1)
            # Переходим к фазе подкидывания перед взятием
            self.game_state.decline_defense()
            return
        
        # Отбиваемся
        print(f"{player.name} отбивается...")
        time.sleep(1)
        
        while self.game_state.attacking_cards:
            attack_card = self.game_state.attacking_cards[0]  # Первую неотбитую
            
            # Находим минимальную карту для отбивания
            candidates = [c for c in player.hand if c.beats(attack_card, self.game_state.trump)]
            cover_card = min(candidates, key=lambda c: c.rank.value)
            
            print(f"  {attack_card} покрывается {cover_card}")
            self.game_state.make_defense(attack_card, cover_card)
            time.sleep(0.5)
        
        # Все карты отбиты
        print(f"{player.name} успешно отбился!")

    def _process_adding_phase(self) -> None:
        """
        Обрабатывает фазу подкидывания с циклическим сбором решений.
        
        Алгоритм:
        1. Спрашиваем каждого игрока: хочет подкинуть или пас?
        2. Если игрок хочет подкинуть → он выбирает карты → сбрасываем решения остальных
        3. Если игрок пас → переходим к следующему
        4. Если все пасуют или некому подкидывать → завершаем защиту
        """
        from .game_state import GamePhase
        
        if not self.game_state.defender or self.game_state.defender.is_out:
            self.game_state.finish_defense()
            return
        
        # Проверяем лимит карт у защитника
        max_add_limit = self.game_state.get_defender_card_limit()
        if max_add_limit <= 0:
            print(f"\n  У защитника не хватает места для подкидывания.")
            self.game_state.finish_defense()
            return
        
        # Проверяем, есть ли игроки, которые могут подкидывать
        if not self.game_state._players_available_to_add:
            self.game_state.finish_defense()
            return
        
        # Основной цикл сбора решений
        while True:
            # Проверяем, не изменилась ли фаза (игра могла завершиться)
            if self.game_state.current_phase != GamePhase.ADDING_PHASE:
                return
            
            # Проверяем, все ли уже пасовали
            if self.game_state.all_players_passed():
                # Все пасовали — завершаем защиту
                self.game_state.finish_defense()
                return
            
            # Находим следующего игрока без решения
            pending_players = self.game_state.get_players_with_decision(None)
            
            if not pending_players:
                # Все решения приняты, но кто-то хочет подкинуть
                # Находим игроков, которые хотят подкинуть
                want_to_add = self.game_state.get_players_with_decision(True)
                
                if not want_to_add:
                    # Никто не хочет — завершаем
                    self.game_state.finish_defense()
                    return
                
                # Даём подкинуть первому в очереди
                player = want_to_add[0]
                self._handle_player_adding(player)
                
                # После подкидывания фаза переключается на BEATING_PHASE
                # Возвращаемся в основной цикл, чтобы обработать отбивание
                return
            
            # Берём первого непринявшего решение игрока
            player = pending_players[0]
            
            # Проверяем, может ли он вообще подкинуть
            if not self.game_state.can_player_add(player):
                # Не может — автоматически пас
                self.game_state.set_player_decision(player, False)
                continue
            
            # Спрашиваем игрока о подкидывании
            if player.is_human:
                wants_to_add = self._human_decide_add(player)
            else:
                wants_to_add = self._ai_decide_add(player)
            
            # Сохраняем решение
            self.game_state.set_player_decision(player, wants_to_add)
            
            if wants_to_add:
                # Игрок подкидывает карты
                self._handle_player_adding(player)
                
                # После подкидывания фаза переключается на BEATING_PHASE
                # Возвращаемся в основной цикл, чтобы обработать отбивание
                return

    def _human_decide_add(self, player: HumanPlayer) -> bool:
        """
        Спрашивает человека, хочет ли он подкинуть карты.
        
        Returns:
            True если хочет подкинуть, False если пас
        """
        can_add = [c for c in player.hand if c.rank in self.game_state.available_ranks]
        max_add = min(len(can_add), self.game_state.get_defender_card_limit())
        
        if max_add <= 0:
            return False
        
        print(f"\n>>> ВОЗМОЖНО ПОДКИДЫВАНИЕ ({player.name}) <<<")
        print(f"Доступные ранги: {', '.join(str(r) for r in sorted(self.game_state.available_ranks))}")
        print(f"Ваши подходящие карты:")
        for i, card in enumerate(can_add[:max_add]):
            print(f"  [{i}] {card}")
        
        print(f"\n1. Подкинуть карту(ы)")
        print(f"2. Пас")
        
        choice = input("\nВаш выбор (1-2): ").strip()
        return choice == "1"

    def _ai_decide_add(self, player: AIPlayer) -> bool:
        """
        AI решает, хочет ли он подкинуть карты.
        
        Returns:
            True если хочет подкинуть, False если пас
        """
        # Получаем решение AI
        cards = player.get_action(
            self.game_state,
            'add_cards',
            available_ranks=self.game_state.available_ranks,
            max_cards=self.game_state.get_defender_card_limit()
        )
        
        return len(cards) > 0

    def _handle_player_adding(self, player: Player) -> None:
        """
        Обрабатывает подкидывание карт игроком.
        
        Args:
            player: Игрок, который подкидывает карты
        """
        if player.is_human:
            self._human_add_cards(player)
        else:
            self._ai_add_cards(player)
        
        # После подкидывания возвращаемся к фазе отбивания
        # чтобы защитник мог отбить подкинутые карты
        from .game_state import GamePhase
        self.game_state._set_phase(GamePhase.BEATING_PHASE)

    def _human_add_cards(self, player: HumanPlayer) -> None:
        """Человек выбирает и подкидывает карты."""
        can_add = [c for c in player.hand if c.rank in self.game_state.available_ranks]
        max_add = min(len(can_add), self.game_state.get_defender_card_limit())
        
        if max_add <= 0:
            return
        
        print(f"\nВыберите карты для подкидывания (макс. {max_add}):")
        for i, card in enumerate(can_add[:max_add]):
            print(f"  [{i}] {card}")
        
        try:
            user_input = input(f"Введите номера карт (0-{max_add-1}, через пробел): ").strip()
            if not user_input:
                return
            
            indices = [int(x) for x in user_input.split()]
            cards = [can_add[i] for i in indices if 0 <= i < len(can_add)]
            
            if cards:
                self.game_state.add_cards_from_player(player, cards)
                print(f"Вы подкинули: {', '.join(str(c) for c in cards)}")
                time.sleep(0.5)
                
        except (ValueError, IndexError) as e:
            print(f"Ошибка ввода: {e}")

    def _ai_add_cards(self, player: AIPlayer) -> None:
        """AI выбирает и подкидывает карты."""
        # Получаем решение AI
        cards = player.get_action(
            self.game_state,
            'add_cards',
            available_ranks=self.game_state.available_ranks,
            max_cards=self.game_state.get_defender_card_limit()
        )
        
        if cards:
            print(f"\n>>> {player.name} подкидывает: {', '.join(str(c) for c in cards)} <<<")
            self.game_state.add_cards_from_player(player, cards)
            time.sleep(1)

    def _human_add(self, player: HumanPlayer, max_add: int) -> None:
        """DEPRECATED: Устаревший метод, заменён на _human_decide_add и _human_add_cards."""
        # Оставлен для совместимости, но не используется
        wants_to_add = self._human_decide_add(player)
        if wants_to_add:
            self._handle_player_adding(player)

    def _ai_add(self, player: AIPlayer, max_add: int) -> None:
        """DEPRECATED: Устаревший метод, заменён на _ai_decide_add и _ai_add_cards."""
        # Оставлен для совместимости, но не используется
        wants_to_add = self._ai_decide_add(player)
        if wants_to_add:
            self._handle_player_adding(player)

    def _process_round_end(self) -> None:
        """Обрабатывает конец кона."""
        print("\n" + "=" * 60)
        print("КОН КОНЧИЛСЯ")
        print("=" * 60)
        
        # Завершаем кон (добор карт, проверка окончания игры)
        self.game_state.end_round()
        
        input("\nНажмите Enter для продолжения...")

    def _show_game_over(self) -> None:
        """Показывает экран окончания игры."""
        loser = self.game_state.get_winner()  # Это проигравший (дурак)
        
        self.display.full_render(self.game_state, self.human)
        self.display.show_game_over(loser)
        
        # Показываем информацию о логе
        print(f"\nПолный лог игры сохранён в файл: game_log.txt")
        print("\nСпасибо за игру!")


def get_deck_type() -> DeckType:
    """Запрашивает у пользователя тип колоды."""
    print("\nВыберите колоду:")
    print("1. 24 карты (9, 10, J, Q, K, A) - подходит для 2-4 игроков")
    print("2. 36 карт (6, 7, 8, 9, 10, J, Q, K, A) - подходит для 2-6 игроков")
    print("3. 52 карты (2-10, J, Q, K, A) - подходит для 2-6 игроков")
    
    while True:
        choice = input("\nВаш выбор (1-3): ").strip()
        if choice == "1":
            return DeckType.DECK_24
        elif choice == "2":
            return DeckType.DECK_36
        elif choice == "3":
            return DeckType.DECK_52
        print("Неверный выбор. Попробуйте снова.")


def get_num_players(deck_type: DeckType) -> int:
    """Запрашивает у пользователя количество игроков."""
    if deck_type == DeckType.DECK_24:
        max_players = 4
        print(f"\nВыберите количество игроков (2-{max_players}):")
    else:
        max_players = 6
        print(f"\nВыберите количество игроков (2-{max_players}):")
    
    while True:
        try:
            num = int(input(f"Количество игроков: ").strip())
            if 2 <= num <= max_players:
                return num
            print(f"Неверное количество. Должно быть от 2 до {max_players}.")
        except ValueError:
            print("Введите число.")


def main():
    """Точка входа."""
    print("=" * 60)
    print("  ПЕРЕВОДНОЙ ДУРАК")
    print("=" * 60)
    print()
    
    # Выбор режима игры
    print("Выберите режим игры:")
    print("1. Играть против AI")
    print("2. Наблюдать за AI")
    
    mode_choice = input("\nВаш выбор (1-2): ").strip()
    
    human_player = (mode_choice == "1")
    
    # Выбор колоды
    deck_type = get_deck_type()
    
    # Выбор количества игроков
    num_players = get_num_players(deck_type)
    
    # Если играет человек, он всегда первый
    if human_player and num_players < 2:
        num_players = 2
    
    print(f"\n{'=' * 60}")
    print(f"  Игра начинается!")
    print(f"  Колода: {deck_type.value} карт")
    print(f"  Игроков: {num_players}")
    print(f"  Режим: {'Человек против AI' if human_player else 'Только AI'}")
    print(f"{'=' * 60}\n")
    
    # Создаём и запускаем игру
    controller = GameController(
        num_players=num_players, 
        human_player=human_player,
        deck_type=deck_type
    )
    controller.run()


if __name__ == "__main__":
    main()