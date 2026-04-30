"""
Модуль player.py
================
Базовый класс игрока и реализации HumanPlayer и AIPlayer.
"""

from __future__ import annotations

import random
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, List, Optional, Set, Tuple

from .cards import Card, Rank, Suit

if TYPE_CHECKING:
    from .game_state import GameState


@dataclass
class Player:
    """
    Базовый класс игрока.
    
    Attributes:
        name: Имя игрока
        hand: Карты в руке
        is_human: Человек ли это
        is_out: Вышел ли из игры (закончились карты)
        trumps_on_right: Козыри справа (True) или слева (False)
    """
    name: str
    hand: List[Card] = field(default_factory=list)
    is_human: bool = False
    is_out: bool = False
    trumps_on_right: bool = False

    def __post_init__(self):
        """Инициализирует руку пустым списком, если не передана."""
        if self.hand is None:
            self.hand = []

    def add_cards(self, cards: List[Card], trump: Optional[Suit] = None) -> None:
        """
        Добавляет карты в руку.
        
        Args:
            cards: Список карт для добавления
            trump: Козырная масть для сортировки
        """
        self.hand.extend(cards)
        # Сортируем руку для удобства
        self._sort_hand(trump)

    def _sort_hand(self, trump: Optional[Suit] = None) -> None:
        """Сортирует руку в зависимости от настройки trumps_on_right."""
        if trump is None:
            # Без козыря - просто по масти и рангу
            self.hand.sort(key=lambda c: (c.suit.value, c.rank.value))
        elif self.trumps_on_right:
            # Козыри справа: сначала не-козыри, потом козыри
            self.hand.sort(key=lambda c: (
                0 if c.suit != trump else 1,  # Non-trumps first (group 0), trumps last (group 1)
                c.suit.value,  # Then by suit (same for all, but consistent)
                c.rank.value  # Then by rank
            ))
        else:
            # Козыри слева (по умолчанию): сначала козыри, потом остальные
            self.hand.sort(key=lambda c: (
                0 if c.suit == trump else 1,  # Trumps first (group 0), non-trumps last (group 1)
                c.suit.value,  # Then by suit (same for all, but consistent)
                c.rank.value  # Then by rank
            ))

    def set_trumps_position(self, on_right: bool) -> None:
        """Устанавливает положение козырей и пересортирует руку."""
        if self.trumps_on_right != on_right:
            self.trumps_on_right = on_right
            # Пересортируем текущую руку
            self._sort_hand(None)  # Will need trump context, handled externally

    def remove_cards(self, cards: List[Card]) -> bool:
        """
        Удаляет карты из руки.
        
        Args:
            cards: Список карт для удаления
            
        Returns:
            True, если все карты были удалены успешно
            
        Raises:
            ValueError: Если какой-то карты нет в руке
        """
        for card in cards:
            if card not in self.hand:
                raise ValueError(f"Карты {card} нет в руке игрока {self.name}")
        
        for card in cards:
            self.hand.remove(card)
        
        # Проверяем, вышел ли игрок
        if not self.hand and not self.is_out:
            self.is_out = True
            
        return True

    def remove_card(self, card: Card) -> bool:
        """
        Удаляет одну карту из руки.
        
        Args:
            card: Карта для удаления
            
        Returns:
            True, если карта была удалена
            
        Raises:
            ValueError: Если карты нет в руке
        """
        if card not in self.hand:
            raise ValueError(f"Карты {card} нет в руке игрока {self.name}")
        
        self.hand.remove(card)
        
        # Проверяем, вышел ли игрок
        if not self.hand and not self.is_out:
            self.is_out = True
            
        return True

    def has_card(self, card: Card) -> bool:
        """Проверяет, есть ли карта в руке."""
        return card in self.hand

    def has_rank(self, rank: Rank) -> List[Card]:
        """Возвращает все карты заданного ранга из руки."""
        return [c for c in self.hand if c.rank == rank]

    def get_trumps(self, trump: Suit) -> List[Card]:
        """Возвращает все козыри из руки."""
        return [c for c in self.hand if c.suit == trump]

    def get_min_beat_card(self, card_to_beat: Card, trump: Suit) -> Optional[Card]:
        """
        Находит минимальную карту, которая бьёт данную.
        
        Стратегия: ищем минимальную подходящую карту, чтобы
        экономить сильные карты.
        
        Args:
            card_to_beat: Карта, которую нужно бить
            trump: Козырная масть
            
        Returns:
            Минимальная подходящая карта или None
        """
        candidates = [c for c in self.hand if c.beats(card_to_beat, trump)]
        if not candidates:
            return None
        # Возвращаем минимальную по рангу
        return min(candidates, key=lambda c: c.rank.value)

    def can_beat(self, card: Card, trump: Suit) -> bool:
        """Проверяет, может ли игрок побить данную карту."""
        return any(c.beats(card, trump) for c in self.hand)

    def __len__(self) -> int:
        """Возвращает количество карт в руке."""
        return len(self.hand)

    def __str__(self) -> str:
        """Строковое представление игрока."""
        status = "ВЫШЕЛ" if self.is_out else f"{len(self.hand)} карт"
        cards = ", ".join(str(c) for c in self.hand)
        return f"{self.name} [{status}]: {cards}"

    def __repr__(self) -> str:
        """Представление для отладки."""
        return f"Player(name={self.name}, cards={len(self.hand)}, out={self.is_out})"


class HumanPlayer(Player):
    """
    Человек-игрок.
    
    Добавляет методы для взаимодействия с консолью.
    """
    
    def __init__(self, name: str):
        """Создаёт человека-игрока."""
        super().__init__(name=name, is_human=True)

    def get_input_cards(self, prompt: str, valid_cards: Optional[List[Card]] = None) -> List[Card]:
        """
        Получает от пользователя ввод карт.
        
        Args:
            prompt: Подсказка для пользователя
            valid_cards: Список допустимых карт (если None, любые из руки)
            
        Returns:
            Список выбранных карт
        """
        print(prompt)
        print(f"Ваша рука: {[f'{i}:{c}' for i, c in enumerate(self.hand)]}")
        
        while True:
            try:
                user_input = input("Введите номера карт через пробел (или 'взять' для взятия): ").strip()
                
                if user_input.lower() in ('взять', 'take', 't'):
                    return []  # Сигнал взятия
                
                if not user_input:
                    print("Ввод пуст. Попробуйте снова.")
                    continue
                
                indices = [int(x) for x in user_input.split()]
                selected = []
                
                for idx in indices:
                    if idx < 0 or idx >= len(self.hand):
                        print(f"Неверный индекс: {idx}")
                        raise ValueError("Invalid index")
                    selected.append(self.hand[idx])
                
                # Проверяем допустимость
                if valid_cards is not None:
                    for card in selected:
                        if card not in valid_cards:
                            print(f"Карта {card} не может быть выбрана сейчас")
                            raise ValueError("Invalid card")
                
                return selected
                
            except ValueError as e:
                print(f"Ошибка ввода: {e}. Попробуйте снова.")
            except Exception as e:
                print(f"Ошибка: {e}. Попробуйте снова.")

    def get_input_card(self, prompt: str, valid_cards: Optional[List[Card]] = None) -> Optional[Card]:
        """
        Получает от пользователя ввод одной карты.
        
        Args:
            prompt: Подсказка
            valid_cards: Список допустимых карт
            
        Returns:
            Выбранная карта или None для отмены
        """
        print(prompt)
        print(f"Ваша рука: {[f'{i}:{c}' for i, c in enumerate(self.hand)]}")
        
        while True:
            try:
                user_input = input("Введите номер карты (или 'отмена' для отмены): ").strip()
                
                if user_input.lower() in ('отмена', 'cancel', 'c'):
                    return None
                
                idx = int(user_input)
                
                if idx < 0 or idx >= len(self.hand):
                    print(f"Неверный индекс: {idx}")
                    continue
                
                card = self.hand[idx]
                
                if valid_cards is not None and card not in valid_cards:
                    print(f"Карта {card} не может быть выбрана сейчас")
                    continue
                
                return card
                
            except ValueError:
                print("Введите число или 'отмена'")
            except Exception as e:
                print(f"Ошибка: {e}")


class AIPlayer(Player):
    """
    AI-игрок с простой, но разумной стратегией.
    """
    
    def __init__(self, name: str, difficulty: str = "normal"):
        """
        Создаёт AI-игрока.
        
        Args:
            name: Имя игрока
            difficulty: Уровень сложности ("easy", "normal", "hard")
        """
        super().__init__(name=name, is_human=False)
        self.difficulty = difficulty

    def decide_attack(self, game_state: GameState) -> List[Card]:
        """
        Решает, какими картами атаковать.
        
        Стратегия:
        - Атакуем младшими картами
        - Все карты одного ранга
        - Предпочитаем не-козыри
        - Не атакуем больше карт, чем у защитника в руке
        
        Args:
            game_state: Текущее состояние игры
            
        Returns:
            Список карт для атаки
        """
        if not self.hand:
            return []
        
        # Определяем максимальное количество карт для атаки
        # (не больше, чем у защитника в руке)
        max_attack_cards = len(self.hand)
        if game_state.defender:
            max_attack_cards = min(max_attack_cards, len(game_state.defender.hand))
        
        if max_attack_cards <= 0:
            return []
        
        # Группируем карты по рангам
        from collections import defaultdict
        rank_groups = defaultdict(list)
        
        for card in self.hand:
            rank_groups[card.rank].append(card)
        
        # Ищем лучшую группу для атаки
        # Приоритет: младшие ранги, не-козыри, но не больше max_attack_cards
        best_group = None
        best_score = float('inf')
        
        trump = game_state.trump
        
        for rank, cards in rank_groups.items():
            # Не берём больше карт, чем позволено
            available_cards = cards[:max_attack_cards]
            
            # Считаем "ценность" группы
            # Младшие карты лучше (меньше score)
            # Не-козыри лучше
            
            avg_rank = sum(c.rank.value for c in available_cards) / len(available_cards)
            trump_count = sum(1 for c in available_cards if c.suit == trump)
            
            # Score: чем меньше, тем лучше
            score = avg_rank + trump_count * 5
            
            if score < best_score:
                best_score = score
                best_group = available_cards
        
        # Берём все карты выбранного ранга (уже ограничены max_attack_cards)
        if best_group:
            return best_group[:]
        
        # Fallback: одна самая младшая карта
        return [min(self.hand, key=lambda c: c.rank.value)]

    def decide_transfer(self, game_state: GameState, attack_rank: Rank) -> Optional[Card]:
        """
        Решает, переводить ли атаку.
        
        Стратегия:
        - Переводим, если есть карта того же ранга
        - И у следующего игрока достаточно карт (не последний)
        - Предпочитаем переводить не-козырём
        
        Args:
            game_state: Текущее состояние игры
            attack_rank: Ранг атакующих карт
            
        Returns:
            Карта для перевода или None
        """
        # Карты того же ранга
        same_rank = self.has_rank(attack_rank)
        
        if not same_rank:
            return None
        
        # Проверяем, может ли следующий игрок принять перевод
        next_player = game_state.get_next_active_player(self)
        if next_player is None:
            return None
        
        # Не переводим, если следующий игрок последний с картами
        # (и мы не хотим сделать его победителем)
        active_players = game_state.get_active_players()
        if len(active_players) == 2:
            # В игре остались только мы и защитник - не переводим
            # (иначе защитник возьмёт и выйдет, а мы останемся дураком)
            pass  # На самом деле, в переводном дураке это нормально
        
        # Предпочитаем не-козырь для перевода
        non_trump = [c for c in same_rank if c.suit != game_state.trump]
        if non_trump:
            return min(non_trump, key=lambda c: c.rank.value)
        
        # Иначе козырь (младший)
        return min(same_rank, key=lambda c: c.rank.value)

    def decide_defense(self, game_state: GameState, attacking_cards: List[Card]) -> Optional[Card]:
        """
        Решает, какой картой отбиваться от одной атакующей карты.
        
        Стратегия:
        - Использовать минимальную подходящую карту
        - Экономить козыри
        
        Args:
            game_state: Текущее состояние игры
            attacking_cards: Атакующие карты (берём первую неотбитую)
            
        Returns:
            Карта для отбивания или None (взять)
        """
        if not attacking_cards:
            return None
        
        # Ищем первую непокрытую карту
        # Но здесь мы получаем только атакующие, так что берём первую
        card_to_beat = attacking_cards[0]
        
        # Ищем минимальную подходящую карту
        beat_card = self.get_min_beat_card(card_to_beat, game_state.trump)
        
        return beat_card

    def decide_take_or_defend(self, game_state: GameState) -> bool:
        """
        Решает, отбиваться или взять карты.
        
        Стратегия:
        - Отбиваемся, если можем побить все карты
        - Иначе берём (рано или поздно всё равно придётся)
        
        Args:
            game_state: Текущее состояние игры
            
        Returns:
            True - отбиваться, False - взять
        """
        # Проверяем, можем ли мы побить все атакующие карты
        attacking = game_state.attacking_cards
        
        # Симулируем отбивание
        temp_hand = self.hand.copy()
        
        for attack_card in attacking:
            # Находим минимальную карту для отбивания
            candidates = [c for c in temp_hand if c.beats(attack_card, game_state.trump)]
            if not candidates:
                # Не можем побить эту карту - берём
                return False
            # Убираем использованную карту из временной руки
            min_card = min(candidates, key=lambda c: c.rank.value)
            temp_hand.remove(min_card)
        
        # Можем побить все карты
        return True

    def decide_add_cards(self, game_state: GameState, available_ranks: Set[Rank], 
                         max_cards: int) -> List[Card]:
        """
        Решает, какие карты подкинуть.
        
        Стратегия:
        - Подкидываем максимально возможное количество
        - Предпочитаем младшие карты
        - Предпочитаем не-козыри
        
        Args:
            game_state: Текущее состояние игры
            available_ranks: Доступные ранги для подкидывания
            max_cards: Максимальное количество карт для подкидывания
            
        Returns:
            Список карт для подкидывания
        """
        if max_cards <= 0 or not available_ranks:
            return []
        
        # Карты подходящих рангов
        candidates = [c for c in self.hand if c.rank in available_ranks]
        
        if not candidates:
            return []
        
        # Сортируем: сначала младшие, сначала не-козыри
        trump = game_state.trump
        candidates.sort(key=lambda c: (c.rank.value, 0 if c.suit == trump else 1))
        
        # Берём максимум max_cards
        return candidates[:max_cards]

    def decide_continue_or_stop(self, game_state: GameState) -> bool:
        """
        Решает, подкидывать ли ещё карты.
        
        Стратегия AI:
        - Подкидываем, пока есть что подкинуть и защитник не взял
        
        Args:
            game_state: Текущее состояние игры
            
        Returns:
            True - продолжить подкидывать, False - остановиться
        """
        # Всегда пытаемся подкинуть, если есть подходящие карты
        # (ограничение по количеству проверяется отдельно)
        return True

    def get_action(self, game_state: GameState, action_type: str, **kwargs) -> any:
        """
        Универсальный метод получения действия от AI.
        
        Args:
            game_state: Текущее состояние игры
            action_type: Тип действия ('attack', 'transfer', 'defend', 
                        'take_or_defend', 'add_cards', 'continue')
            **kwargs: Дополнительные параметры
            
        Returns:
            Результат действия AI
        """
        if action_type == 'attack':
            return self.decide_attack(game_state)
        elif action_type == 'transfer':
            return self.decide_transfer(game_state, kwargs.get('attack_rank'))
        elif action_type == 'defend':
            return self.decide_defense(game_state, kwargs.get('attacking_cards'))
        elif action_type == 'take_or_defend':
            return self.decide_take_or_defend(game_state)
        elif action_type == 'add_cards':
            return self.decide_add_cards(
                game_state,
                kwargs.get('available_ranks', set()),
                kwargs.get('max_cards', 0)
            )
        elif action_type == 'continue':
            return self.decide_continue_or_stop(game_state)
        else:
            raise ValueError(f"Неизвестный тип действия: {action_type}")


def create_player(name: str, is_human: bool = False) -> Player:
    """
    Фабричная функция для создания игрока.
    
    Args:
        name: Имя игрока
        is_human: Человек ли это
        
    Returns:
        HumanPlayer или AIPlayer
    """
    if is_human:
        return HumanPlayer(name)
    else:
        return AIPlayer(name)