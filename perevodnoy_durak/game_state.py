"""
Модуль game_state.py
====================
Содержит класс GameState — ядро игровой логики с машиной состояний.
Реализует все фазы игры и правила переводного дурака.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Dict, List, Optional, Set, Tuple

from .cards import Card, Deck, DeckType, Rank, Suit, create_and_shuffle_deck, find_lowest_trump
from .logger import GameLogger
from .player import AIPlayer, HumanPlayer, Player


class GamePhase(Enum):
    """
    Фазы игры (машина состояний).
    
    Строгое соблюдение схемы из ТЗ:
    - waiting_for_attack
    - attack_in_progress
    - transfer_possible
    - beating_phase
    - adding_phase
    - round_end
    - game_over
    """
    WAITING_FOR_ATTACK = "waiting_for_attack"
    ATTACK_IN_PROGRESS = "attack_in_progress"
    TRANSFER_POSSIBLE = "transfer_possible"
    BEATING_PHASE = "beating_phase"
    ADDING_PHASE = "adding_phase"
    ROUND_END = "round_end"
    GAME_OVER = "game_over"


class GameState:
    """
    Главный класс игрового состояния.
    
    Управляет:
    - Машиной состояний (фазами игры)
    - Игроками и их очерёдностью
    - Картами на столе
    - Правилами валидации
    - Переходами между состояниями
    
    Attributes:
        players: Список всех игроков
        deck: Колода карт
        trump: Козырная масть
        current_phase: Текущая фаза игры
        attacker: Текущий атакующий
        defender: Текущий защитник
        attacking_cards: Неотбитые атакующие карты на столе
        beaten_pairs: Отбитые пары (атака, покрытие)
        available_ranks: Ранги, доступные для подкидывания
        logger: Логгер игровых событий
    """

    def __init__(self, player_names: List[str], human_player_index: int = 0, 
                 deck_type: DeckType = DeckType.DECK_24, trumps_on_right: bool = False):
        """
        Инициализирует новую игру.
        
        Args:
            player_names: Имена игроков (2-4 для колоды 24, 2-6 для колод 36 и 52)
            human_player_index: Какой игрок человек (0 для первого, -1 если все AI)
            deck_type: Тип колоды (DECK_24, DECK_36, DECK_52)
            trumps_on_right: Козыри справа (True) или слева (False)
        """
        self._deck_type = deck_type
        self._trumps_on_right = trumps_on_right
        
        # Валидация количества игроков в зависимости от типа колоды
        num_players = len(player_names)
        if deck_type == DeckType.DECK_24:
            if not 2 <= num_players <= 4:
                raise ValueError("Для колоды 24 карты поддерживается 2-4 игрока")
        else:  # DECK_36 и DECK_52
            if not 2 <= num_players <= 6:
                raise ValueError(f"Для колоды {deck_type.value} карт поддерживается 2-6 игрков")

        self.logger = GameLogger()
        
        # Создаём игроков
        self.players: List[Player] = []
        for i, name in enumerate(player_names):
            is_human = (i == human_player_index and human_player_index >= 0)
            if is_human:
                self.players.append(HumanPlayer(name))
            else:
                self.players.append(AIPlayer(name))
            # Устанавливаем позицию козырей
            self.players[-1].trumps_on_right = trumps_on_right
        
        self.deck: Deck = Deck()
        self.trump: Suit = Suit.SPADES  # Временно, будет установлен при раздаче
        
        # Машина состояний
        self.current_phase: GamePhase = GamePhase.WAITING_FOR_ATTACK
        self.attacker: Optional[Player] = None
        self.defender: Optional[Player] = None
        
        # Карты на столе
        self.attacking_cards: List[Card] = []
        self.beaten_pairs: List[Tuple[Card, Card]] = []
        self.available_ranks: Set[Rank] = set()
        
        # Счётчик для отслеживания, кто уже подкидывал
        self._players_added: Set[str] = set()
        self._current_transfer_chain: List[Player] = []
        
        # Отслеживание решений игроков о подкидывании
        # None = ещё не решил, True = хочет подкинуть, False = пас
        self._players_add_decision: Dict[str, Optional[bool]] = {}
        self._players_available_to_add: Set[str] = set()
        
        # Инициализация игры
        self._initialize_game()

    def _initialize_game(self) -> None:
        """Инициализирует игру: колода, раздача, козырь, первый ход."""
        self.logger.game_started(len(self.players), [p.name for p in self.players])
        
        # Создаём и перемешиваем колоду нужного типа
        self.deck = create_and_shuffle_deck(self._deck_type)
        
        # Раздаём карты
        hands = self.deck.deal(len(self.players))
        
        for i, (player, hand) in enumerate(zip(self.players, hands)):
            player.add_cards(hand, self.trump)
            self.logger.cards_dealt(player.name, hand, i)
            self.logger.hand_state(player.name, player.hand, len(player.hand))
        
        # Устанавливаем козырь
        self.trump = self.deck.trump
        
        # Fallback: если козырь не установлен (маловероятно), берём случайную масть
        if self.trump is None:
            import random
            self.trump = random.choice(list(Suit))
            self.logger.trump_set(self.trump, None)
        elif self.deck.trump_card:
            self.logger.trump_set(self.trump, self.deck.trump_card)
        
        self.logger.deck_state(self.deck.cards_remaining, self.trump)
        
        # Определяем первого атакующего
        self._determine_first_attacker()
        
        # Пересортируем руки с учётом реального козыря
        self._resort_all_hands()
        
        # Начинаем первую фазу
        self._set_phase(GamePhase.WAITING_FOR_ATTACK)

    def _determine_first_attacker(self) -> None:
        """Определяет первого атакующего по правилам."""
        import random
        
        # Ищем игрока с самым младшим козырем
        lowest_trump_holder = None
        lowest_trump_card = None
        
        for player in self.players:
            lowest = find_lowest_trump(player.hand, self.trump)
            if lowest is not None:
                if (lowest_trump_card is None or 
                    lowest.rank < lowest_trump_card.rank):
                    lowest_trump_card = lowest
                    lowest_trump_holder = player
        
        if lowest_trump_holder:
            self.attacker = lowest_trump_holder
            reason = f"младший козырь {lowest_trump_card}"
        else:
            # Жребий - случайный игрок
            self.attacker = random.choice(self.players)
            reason = "жребий (нет козырей)"
        
        # Определяем защитника (следующий по кругу)
        self.defender = self._get_next_player(self.attacker)
        
        self.logger.first_attacker_determined(self.attacker.name, reason)
        self.logger.next_attacker(self.defender.name, "первый защитник")

    def _get_next_player(self, current: Player) -> Optional[Player]:
        """
        Получает следующего активного игрока по часовой стрелке.
        
        Args:
            current: Текущий игрок
            
        Returns:
            Следующий игрок или None
        """
        current_idx = self.players.index(current)
        num_players = len(self.players)
        
        for i in range(1, num_players + 1):
            next_idx = (current_idx + i) % num_players
            next_player = self.players[next_idx]
            if not next_player.is_out:
                return next_player
        
        return None

    def get_next_active_player(self, current: Player) -> Optional[Player]:
        """Публичный метод для получения следующего активного игрока."""
        return self._get_next_player(current)

    def get_active_players(self) -> List[Player]:
        """Возвращает список активных игроков (не вышедших)."""
        return [p for p in self.players if not p.is_out]

    def _set_phase(self, new_phase: GamePhase) -> None:
        """
        Изменяет фазу игры с логированием.
        
        Args:
            new_phase: Новая фаза
        """
        old_phase = self.current_phase
        self.current_phase = new_phase
        self.logger.phase_changed(old_phase.value, new_phase.value)

    # ==================== ВАЛИДАЦИЯ ДЕЙСТВИЙ ====================

    def validate_attack(self, player: Player, cards: List[Card]) -> Tuple[bool, str]:
        """
        Проверяет, может ли игрок атаковать этими картами.
        
        Правила:
        1. Игрок должен быть атакующим
        2. Все карты должны быть одного ранга
        3. Все карты должны быть в руке игрока
        4. Количество карт атаки не должно превышать количество карт защитника
        
        Args:
            player: Игрок
            cards: Карты для атаки
            
        Returns:
            (успех, сообщение об ошибке)
        """
        if player != self.attacker:
            return False, "Только атакующий может атаковать"
        
        if self.current_phase != GamePhase.WAITING_FOR_ATTACK:
            return False, "Сейчас не фаза атаки"
        
        if not cards:
            return False, "Нужно выложить хотя бы одну карту"
        
        # Проверяем, что все карты в руке
        for card in cards:
            if not player.has_card(card):
                return False, f"Карты {card} нет в руке"
        
        # Проверяем, что все карты одного ранга
        ranks = {c.rank for c in cards}
        if len(ranks) != 1:
            return False, "Все карты атаки должны быть одного достоинства"
        
        # Проверяем, что у защитника достаточно карт для защиты
        if self.defender and len(cards) > len(self.defender.hand):
            return False, f"Нельзя атаковать {len(cards)} картами: у защитника только {len(self.defender.hand)} карт"
        
        return True, "OK"

    def validate_transfer(self, player: Player, card: Card) -> Tuple[bool, str]:
        """
        Проверяет, может ли игрок перевести атаку.
        
        Правила:
        1. Игрок должен быть защитником
        2. Карта должна быть того же ранга, что и атака
        3. У следующего игрока должно быть место
        
        Args:
            player: Игрок (защитник)
            card: Карта для перевода
            
        Returns:
            (успех, сообщение об ошибке)
        """
        if player != self.defender:
            return False, "Только защитник может переводить"
        
        if self.current_phase not in (GamePhase.ATTACK_IN_PROGRESS, 
                                       GamePhase.TRANSFER_POSSIBLE):
            return False, "Сейчас нельзя переводить"
        
        if not self.attacking_cards:
            return False, "Нет атакующих карт для перевода"
        
        # Проверяем ранг
        attack_rank = self.attacking_cards[0].rank
        if card.rank != attack_rank:
            return False, f"Для перевода нужна карта ранга {attack_rank}"
        
        if not player.has_card(card):
            return False, f"Карты {card} нет в руке"
        
        # Проверяем, может ли следующий игрок принять
        next_player = self._get_next_player(player)
        if next_player is None:
            return False, "Некому переводить"
        
        # Проверяем, хватит ли места у следующего
        # Следующий должен иметь столько же карт, сколько атакующих + перевод
        future_attack_count = len(self.attacking_cards) + 1
        if len(next_player.hand) < future_attack_count:
            return False, f"У {next_player.name} недостаточно карт для защиты"
        
        return True, "OK"

    def validate_defense(self, player: Player, attacking_card: Card, 
                         covering_card: Card) -> Tuple[bool, str]:
        """
        Проверяет, может ли защитник покрыть карту.
        
        Правила:
        1. Игрок должен быть защитником
        2. Карта должна бить атакующую
        3. Карта должна быть в руке
        
        Args:
            player: Защитник
            attacking_card: Отбиваемая карта
            covering_card: Покрывающая карта
            
        Returns:
            (успех, сообщение об ошибке)
        """
        if player != self.defender:
            return False, "Только защитник может отбиваться"
        
        if self.current_phase not in (GamePhase.BEATING_PHASE, 
                                       GamePhase.ADDING_PHASE):
            return False, "Сейчас не фаза отбивания"
        
        if attacking_card not in self.attacking_cards:
            return False, "Эта карта не на столе"
        
        if not player.has_card(covering_card):
            return False, f"Карты {covering_card} нет в руке"
        
        if not covering_card.beats(attacking_card, self.trump):
            return False, f"{covering_card} не бьёт {attacking_card}"
        
        return True, "OK"

    def validate_add_cards(self, player: Player, cards: List[Card]) -> Tuple[bool, str]:
        """
        Проверяет, может ли игрок подкинуть карты.
        
        Правила:
        1. Игрок не защитник (атакующий может подкидывать)
        2. Ранг карт должен быть в available_ranks
        3. Не превышен лимит карт у защитника
        
        Args:
            player: Игрок
            cards: Карты для подкидывания
            
        Returns:
            (успех, сообщение об ошибке)
        """
        if player == self.defender:
            return False, "Защитник не может подкидывать"
        
        if self.current_phase != GamePhase.ADDING_PHASE:
            return False, "Сейчас не фаза подкидывания"
        
        if not cards:
            return False, "Нет карт для подкидывания"
        
        # Проверяем лимит
        if self.defender:
            max_cards = len(self.defender.hand) - len(self.attacking_cards)
            if len(cards) > max_cards:
                return False, f"Нельзя подкинуть больше {max_cards} карт"
        
        # Проверяем ранги
        for card in cards:
            if not player.has_card(card):
                return False, f"Карты {card} нет в руке"
            
            if card.rank not in self.available_ranks:
                return False, f"Ранг {card.rank} недоступен для подкидывания"
        
        return True, "OK"

    # ==================== ДЕЙСТВИЯ ====================

    def make_attack(self, cards: List[Card]) -> bool:
        """
        Выполняет атаку.
        
        Args:
            cards: Карты для атаки
            
        Returns:
            True, если атака успешна
        """
        if self.attacker is None:
            return False
        
        valid, msg = self.validate_attack(self.attacker, cards)
        if not valid:
            self.logger.validation_failed(self.attacker.name, "атака", msg)
            return False
        
        # Удаляем карты из руки
        self.attacker.remove_cards(cards)
        
        # Кладём на стол
        self.attacking_cards = cards.copy()
        self.available_ranks = {cards[0].rank}
        
        self.logger.attack(self.attacker.name, cards)
        self.logger.hand_state(self.attacker.name, self.attacker.hand, 
                               len(self.attacker.hand))
        
        # Переходим к проверке перевода
        self._set_phase(GamePhase.ATTACK_IN_PROGRESS)
        
        return True

    def attempt_transfer(self, card: Card) -> bool:
        """
        Пытается перевести атаку.
        
        Args:
            card: Карта для перевода
            
        Returns:
            True, если перевод успешен
        """
        if self.defender is None:
            return False
        
        valid, msg = self.validate_transfer(self.defender, card)
        
        if not valid:
            self.logger.transfer_declined(self.defender.name, msg)
            return False
        
        # Выполняем перевод
        old_defender = self.defender
        old_defender.remove_card(card)
        
        # Добавляем карту к атаке
        self.attacking_cards.append(card)
        
        # Новый защитник - следующий игрок
        new_defender = self._get_next_player(old_defender)
        
        self.logger.transfer(old_defender.name, card, new_defender.name)
        self.logger.hand_state(old_defender.name, old_defender.hand, 
                               len(old_defender.hand))
        
        # Сохраняем в цепочке переводов
        self._current_transfer_chain.append(old_defender)
        
        # Меняем защитника
        self.defender = new_defender
        
        # Прежний защитник (переводивший) становится новым атакующим
        self.attacker = old_defender
        
        # Проверяем, может ли новый защитник перевести дальше
        self._set_phase(GamePhase.TRANSFER_POSSIBLE)
        
        return True

    def decline_transfer(self) -> None:
        """Защитник отказывается от перевода."""
        if self.defender:
            self.logger.transfer_declined(self.defender.name, "решил отбиваться")
        
        # Переходим к фазе отбивания
        self._set_phase(GamePhase.BEATING_PHASE)

    def make_defense(self, attacking_card: Card, covering_card: Card) -> bool:
        """
        Защитник покрывает одну атакующую карту.
        
        Args:
            attacking_card: Отбиваемая карта
            covering_card: Покрывающая карта
            
        Returns:
            True, если отбивание успешно
        """
        if self.defender is None:
            return False
        
        valid, msg = self.validate_defense(self.defender, attacking_card, 
                                          covering_card)
        if not valid:
            self.logger.validation_failed(self.defender.name, "отбивание", msg)
            return False
        
        # Удаляем покрывающую карту из руки
        self.defender.remove_card(covering_card)
        
        # Переносим атакующую карту в отбитые
        self.attacking_cards.remove(attacking_card)
        self.beaten_pairs.append((attacking_card, covering_card))
        
        # Добавляем ранг покрывающей карты в доступные для подкидывания
        self.available_ranks.add(covering_card.rank)
        
        self.logger.beat(self.defender.name, attacking_card, covering_card)
        self.logger.hand_state(self.defender.name, self.defender.hand, 
                               len(self.defender.hand))
        
        return True

    def decline_defense(self) -> None:
        """
        Защитник решает взять карты (отказ от отбивания).
        Переходим к фазе подкидывания перед взятием.
        """
        if self.defender:
            self.logger.transfer_declined(self.defender.name, "решил взять карты")
        
        # Инициализируем фазу подкидывания перед взятием
        self._start_pre_take_adding_phase()

    def _start_pre_take_adding_phase(self) -> None:
        """
        Инициализирует фазу подкидывания перед тем как защитник заберет карты.
        """
        # Проверяем, может ли кто-то подкинуть карты
        self.update_players_available_to_add()
        
        # Если некому подкидывать - сразу завершаем взятие
        if not self._players_available_to_add:
            self._complete_take()
            return
        
        # Проверяем, есть ли у кого-то карты для подкидывания
        has_anyone_cards = False
        for player in self.players:
            if player.name in self._players_available_to_add:
                if self.can_player_add(player):
                    has_anyone_cards = True
                    break
        
        if not has_anyone_cards:
            # Никто не может подкинуть - завершаем взятие
            self._complete_take()
            return
        
        # Инициализируем решения игроков
        self.reset_player_decisions()
        
        # Переходим в фазу подкидывания
        self._set_phase(GamePhase.ADDING_PHASE)

    def take_cards(self) -> None:
        """
        Защитник берёт все карты со стола (устаревший метод).
        Теперь используется decline_defense() + _complete_take().
        """
        self._complete_take()

    def _complete_take(self) -> None:
        """
        Завершает взятие: защитник забирает все карты со стола.
        """
        if self.defender is None:
            return
        
        # Собираем все карты со стола
        all_cards = self.attacking_cards.copy()
        for attack, cover in self.beaten_pairs:
            all_cards.append(attack)
            all_cards.append(cover)
        
        # Даём защитнику
        self.defender.add_cards(all_cards, self.trump)
        
        self.logger.take_cards(self.defender.name, all_cards)
        self.logger.hand_state(self.defender.name, self.defender.hand, 
                               len(self.defender.hand))
        
        # Очищаем стол
        self._clear_table()
        
        # Смена атакующего (следующий после защитника)
        new_attacker = self._get_next_player(self.defender)
        if new_attacker:
            self.attacker = new_attacker
            self.defender = self._get_next_player(new_attacker)
            self.logger.next_attacker(self.attacker.name, "следующий после взятия")
        
        # Переходим к концу кона
        self._set_phase(GamePhase.ROUND_END)

    def add_cards_from_player(self, player: Player, cards: List[Card]) -> bool:
        """
        Игрок подкидывает карты.
        
        Args:
            player: Подкидывающий игрок
            cards: Карты для подкидывания
            
        Returns:
            True, если подкидывание успешно
        """
        valid, msg = self.validate_add_cards(player, cards)
        if not valid:
            self.logger.validation_failed(player.name, "подкидывание", msg)
            return False
        
        # Удаляем карты из руки
        player.remove_cards(cards)
        
        # Добавляем к атаке
        self.attacking_cards.extend(cards)
        
        self.logger.add_cards(player.name, cards)
        self.logger.hand_state(player.name, player.hand, len(player.hand))
        
        self._players_added.add(player.name)
        
        return True

    def finish_defense(self) -> None:
        """Защитник закончил отбиваться."""
        if not self.attacking_cards:
            # Все карты отбиты
            self.logger.round_end(True, self.defender.name)
            
            # Переносим в отбой
            self._clear_table()
            
            # Защитник становится атакующим (если не вышел)
            if self.defender.is_out:
                # Игрок отбился и вышел - ход переходит к следующему
                self.attacker = self._find_next_active(self.defender)
                reason = "следующий за отбившимся (отбившийся вышел)"
            else:
                self.attacker = self.defender
                reason = "успешно отбился"
            
            if self.attacker:
                self.defender = self._get_next_player(self.attacker)
                self.logger.next_attacker(self.attacker.name, reason)
            
            self._set_phase(GamePhase.ROUND_END)
        else:
            # Есть неотбитые карты - защитник должен брать
            self.take_cards()

    def _resort_all_hands(self) -> None:
        """Пересортировывает руки всех игроков с учётом козыря и настройки trumps_on_right."""
        for player in self.players:
            if player.hand:
                if player.trumps_on_right:
                    # Козыри справа: сначала не-козыри, потом козыри
                    sorted_hand = sorted(player.hand, key=lambda c: (
                        0 if c.suit != self.trump else 1,  # Non-trumps first (group 0), trumps last (group 1)
                        c.suit.value,  # Then by suit
                        c.rank.value  # Then by rank
                    ))
                else:
                    # Козыри слева: сначала козыри, потом остальные
                    sorted_hand = sorted(player.hand, key=lambda c: (
                        0 if c.suit == self.trump else 1,  # Trumps first (group 0), non-trumps last (group 1)
                        c.suit.value,  # Then by suit
                        c.rank.value  # Then by rank
                    ))
                player.hand = sorted_hand

    def get_trumps_on_right(self) -> bool:
        """Возвращает текущую настройку положения козырей."""
        return self._trumps_on_right

    def _clear_table(self) -> None:
        """Очищает стол после кона."""
        self.attacking_cards = []
        self.beaten_pairs = []
        self.available_ranks = set()
        self._players_added.clear()
        self._current_transfer_chain = []
        self._players_add_decision.clear()
        self._players_available_to_add.clear()

    # ==================== МЕТОДЫ ДЛЯ ПОДКИДЫВАНИЯ ====================

    def update_players_available_to_add(self) -> None:
        """
        Обновляет список игроков, которые могут подкидывать карты.
        Вызывается при переходе к фазе подкидывания.
        """
        self._players_available_to_add.clear()
        
        if not self.defender or self.defender.is_out:
            return
        
        for player in self.players:
            # Пропускаем защитника и вышедших (атакующий может подкидывать)
            if player == self.defender or player.is_out:
                continue
            
            self._players_available_to_add.add(player.name)
        
        # Сбрасываем решения для всех доступных игроков
        self._players_add_decision = {name: None for name in self._players_available_to_add}

    def reset_player_decisions(self) -> None:
        """Сбрасывает решения всех игроков (вызывается после добавления карт)."""
        for name in self._players_available_to_add:
            # Проверяем, может ли игрок вообще подкинуть что-то
            player = next((p for p in self.players if p.name == name), None)
            if player:
                can_add = any(c.rank in self.available_ranks for c in player.hand)
                # Если не может подкинуть — считаем что пас
                if not can_add:
                    self._players_add_decision[name] = False
                else:
                    self._players_add_decision[name] = None

    def can_player_add(self, player: Player) -> bool:
        """
        Проверяет, может ли игрок подкинуть карты.
        
        Args:
            player: Игрок для проверки
            
        Returns:
            True, если игрок может подкинуть карты
        """
        if player.name not in self._players_available_to_add:
            return False
        
        # Проверяем лимит карт у защитника
        if self.defender:
            max_cards = len(self.defender.hand) - len(self.attacking_cards)
            if max_cards <= 0:
                return False
        
        # Проверяем, есть ли у игрока карты нужного ранга
        return any(c.rank in self.available_ranks for c in player.hand)

    def all_players_passed(self) -> bool:
        """
        Проверяет, все ли игроки пасовали (или не могут подкинуть).
        
        Returns:
            True, если никто не хочет/не может подкидывать
        """
        for name, decision in self._players_add_decision.items():
            if decision is None:
                # Кто-то ещё не решил
                return False
            if decision is True:
                # Кто-то хочет подкинуть
                return False
        return True

    def has_pending_decisions(self) -> bool:
        """
        Проверяет, есть ли игроки, которые ещё не приняли решение.
        
        Returns:
            True, если есть непринятые решения
        """
        return any(d is None for d in self._players_add_decision.values())

    def set_player_decision(self, player: Player, wants_to_add: bool) -> None:
        """
        Устанавливает решение игрока о подкидывании.
        
        Args:
            player: Игрок
            wants_to_add: True если хочет подкинуть, False если пас
        """
        if player.name in self._players_add_decision:
            self._players_add_decision[player.name] = wants_to_add

    def get_players_with_decision(self, decision: Optional[bool]) -> List[Player]:
        """
        Возвращает игроков с определённым решением.
        
        Args:
            decision: None (не решил), True (хочет подкинуть), False (пас)
            
        Returns:
            Список игроков
        """
        result = []
        for name, d in self._players_add_decision.items():
            if d == decision:
                player = next((p for p in self.players if p.name == name), None)
                if player:
                    result.append(player)
        return result

    def end_round(self) -> None:
        """
        Завершает кон: добор карт, проверка окончания игры.
        """
        if self.current_phase != GamePhase.ROUND_END:
            return
        
        # Добор карт (начиная с атакующего)
        self._draw_cards()
        
        # Проверяем, не закончилась ли игра
        if self._check_game_over():
            self._set_phase(GamePhase.GAME_OVER)
            return
        
        # Проверяем, не вышел ли текущий атакующий
        if self.attacker and self.attacker.is_out:
            # Находим нового атакующего
            self.attacker = self._find_next_active(self.attacker)
            if self.attacker:
                self.defender = self._get_next_player(self.attacker)
                self.logger.next_attacker(self.attacker.name, 
                                          "предыдущий вышел")
        
        # Проверяем защитника
        if self.defender and self.defender.is_out:
            self.defender = self._find_next_active(self.defender)
        
        # Начинаем новый кон
        self._set_phase(GamePhase.WAITING_FOR_ATTACK)

    def _draw_cards(self) -> None:
        """
        Добор карт до 6 (начиная с атакующего).
        """
        # Начинаем с атакующего, затем по порядку
        start_idx = self.players.index(self.attacker) if self.attacker else 0
        
        for i in range(len(self.players)):
            player_idx = (start_idx + i) % len(self.players)
            player = self.players[player_idx]
            
            if player.is_out:
                continue
            
            cards_needed = 6 - len(player.hand)
            if cards_needed > 0:
                drawn = self.deck.draw_cards(cards_needed)
                if drawn:
                    player.add_cards(drawn, self.trump)
                    self.logger.draw_cards(player.name, drawn, len(drawn))
                    self.logger.hand_state(player.name, player.hand, 
                                           len(player.hand))
        
        self.logger.deck_state(self.deck.cards_remaining, self.trump)

    def _find_next_active(self, current: Player) -> Optional[Player]:
        """Находит следующего активного игрока."""
        idx = self.players.index(current)
        for i in range(1, len(self.players) + 1):
            next_idx = (idx + i) % len(self.players)
            player = self.players[next_idx]
            if not player.is_out:
                return player
        return None

    def _check_game_over(self) -> bool:
        """
        Проверяет, закончилась ли игра.
        
        Игра заканчивается, когда остался один игрок с картами.
        
        Returns:
            True, если игра окончена
        """
        active = self.get_active_players()
        
        if len(active) == 1:
            # Один игрок остался - он дурак
            loser = active[0]
            self.logger.game_over(loser.name)
            self.logger.log_final_state(self.players)
            return True
        
        # Также проверяем, не закончилась ли колода и карты у всех
        if not self.deck and len(active) == 0:
            # Ничья (все вышли одновременно)
            self.logger.game_over("НИЧЬЯ")
            return True
        
        return False

    # ==================== УТИЛИТЫ ====================

    def get_defender_card_limit(self) -> int:
        """Возвращает лимит карт для подкидывания."""
        if self.defender is None:
            return 0
        return len(self.defender.hand) - len(self.attacking_cards)

    def can_anyone_transfer(self) -> bool:
        """Проверяет, может ли текущий защитник перевести."""
        if self.defender is None or not self.attacking_cards:
            return False
        
        attack_rank = self.attacking_cards[0].rank
        same_rank = self.defender.has_rank(attack_rank)
        
        if not same_rank:
            return False
        
        # Проверяем, может ли следующий принять
        next_player = self._get_next_player(self.defender)
        if next_player is None:
            return False
        
        future_count = len(self.attacking_cards) + 1
        return len(next_player.hand) >= future_count

    def is_game_over(self) -> bool:
        """Проверяет, окончена ли игра."""
        return self.current_phase == GamePhase.GAME_OVER

    def get_winner(self) -> Optional[Player]:
        """Возвращает победителя (или дурака в конце)."""
        if not self.is_game_over():
            return None
        
        active = self.get_active_players()
        if len(active) == 1:
            return active[0]  # Это дурак
        
        return None

    def __repr__(self) -> str:
        """Представление для отладки."""
        return (f"GameState(phase={self.current_phase.value}, "
                f"attacker={self.attacker.name if self.attacker else None}, "
                f"defender={self.defender.name if self.defender else None}, "
                f"attacking={len(self.attacking_cards)})")