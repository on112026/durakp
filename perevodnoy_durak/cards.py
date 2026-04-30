"""
Модуль cards.py
===============
Содержит определения карт, мастей, достоинств и колоды для игры "Переводной дурак".
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from enum import Enum, IntEnum
from typing import List, Optional, Set


class Suit(Enum):
    """
    Масти карт.
    Используем Unicode-символы для красивого отображения.
    """
    SPADES = ("♠", "Пики", "black")
    HEARTS = ("♥", "Черви", "red")
    DIAMONDS = ("♦", "Бубны", "red")
    CLUBS = ("♣", "Трефы", "black")

    def __init__(self, symbol: str, name_ru: str, color: str):
        self.symbol = symbol
        self.name_ru = name_ru
        self.color = color

    def __str__(self) -> str:
        return self.symbol


class Rank(IntEnum):
    """
    Достоинства карт для игры в дурака.
    Чем больше значение, тем старше карта.
    """
    # Для 52-карточной колоды
    TWO = 2     # 2
    THREE = 3   # 3
    FOUR = 4    # 4
    FIVE = 5    # 5
    SIX = 6     # 6
    SEVEN = 7   # 7
    EIGHT = 8   # 8
    # Для всех колод
    NINE = 9    # 9
    TEN = 10    # 10
    JACK = 11   # Валет
    QUEEN = 12  # Дама
    KING = 13   # Король
    ACE = 14    # Туз

    def __str__(self) -> str:
        """Строковое представление достоинства."""
        names = {
            Rank.TWO: "2",
            Rank.THREE: "3",
            Rank.FOUR: "4",
            Rank.FIVE: "5",
            Rank.SIX: "6",
            Rank.SEVEN: "7",
            Rank.EIGHT: "8",
            Rank.NINE: "9",
            Rank.TEN: "10",
            Rank.JACK: "J",
            Rank.QUEEN: "Q",
            Rank.KING: "K",
            Rank.ACE: "A",
        }
        return names[self]


class DeckType(Enum):
    """
    Типы колод для игры в дурака.
    """
    DECK_24 = 24  # 24 карты (9, 10, J, Q, K, A)
    DECK_36 = 36  # 36 карт (6, 7, 8, 9, 10, J, Q, K, A)
    DECK_52 = 52  # 52 карты (2-10, J, Q, K, A)


@dataclass(frozen=True, order=True)
class Card:
    """
    Карта в игре.
    
    Attributes:
        rank: Достоинство карты (Rank)
        suit: Масть карты (Suit)
    """
    rank: Rank
    suit: Suit

    def __str__(self) -> str:
        """Строковое представление карты, например: 'A♠' или '10♥'."""
        return f"{self.rank}{self.suit}"

    def __repr__(self) -> str:
        """Подробное представление для отладки."""
        return f"Card({self.rank.name}, {self.suit.name})"

    def beats(self, other: Card, trump: Suit) -> bool:
        """
        Проверяет, бьёт ли текущая карта другую карту.
        
        Правила:
        1. Козырь бьёт любую не-козырную карту
        2. Карты одной масти: старшая бьёт младшую
        3. Разные масти (не козыри): не бьют друг друга
        
        Args:
            other: Карта, которую нужно покрыть
            trump: Козырная масть
            
        Returns:
            True, если текущая карта бьёт other
        """
        # Козырь бьёт не-козырь
        if self.suit == trump and other.suit != trump:
            return True
        
        # Не-козырь не бьёт козырь
        if self.suit != trump and other.suit == trump:
            return False
        
        # Обе козырные или обе не-козырные одной масти
        if self.suit == other.suit:
            return self.rank > other.rank
        
        # Разные масти и ни одна не козырь - не бьёт
        return False

    @property
    def is_trump(self, trump: Optional[Suit] = None) -> bool:
        """Проверяет, является ли карта козырной."""
        if trump is None:
            return False
        return self.suit == trump


class Deck:
    """
    Колода карт для игры в дурака.
    
    Поддерживает три типа колод: 24, 36 и 52 карты.
    """

    # Достоинства для разных типов колод
    RANKS_24: List[Rank] = [
        Rank.NINE, Rank.TEN, Rank.JACK,
        Rank.QUEEN, Rank.KING, Rank.ACE
    ]
    RANKS_36: List[Rank] = [
        Rank.SIX, Rank.SEVEN, Rank.EIGHT,
        Rank.NINE, Rank.TEN, Rank.JACK,
        Rank.QUEEN, Rank.KING, Rank.ACE
    ]
    RANKS_52: List[Rank] = [
        Rank.TWO, Rank.THREE, Rank.FOUR, Rank.FIVE,
        Rank.SIX, Rank.SEVEN, Rank.EIGHT,
        Rank.NINE, Rank.TEN, Rank.JACK,
        Rank.QUEEN, Rank.KING, Rank.ACE
    ]

    def __init__(self, deck_type: DeckType = DeckType.DECK_24):
        """
        Создаёт новую колоду заданного типа.
        
        Args:
            deck_type: Тип колоды (DECK_24, DECK_36, DECK_52)
        """
        self._deck_type = deck_type
        self._cards: List[Card] = []
        self._trump: Optional[Suit] = None
        self._trump_card: Optional[Card] = None
        self._reset()

    def _get_ranks_for_deck(self) -> List[Rank]:
        """Возвращает список достоинств для текущего типа колоды."""
        if self._deck_type == DeckType.DECK_24:
            return self.RANKS_24
        elif self._deck_type == DeckType.DECK_36:
            return self.RANKS_36
        else:  # DECK_52
            return self.RANKS_52

    def _reset(self) -> None:
        """Создаёт полную колоду."""
        self._cards = []
        ranks = self._get_ranks_for_deck()
        for suit in Suit:
            for rank in ranks:
                self._cards.append(Card(rank, suit))
        self._trump = None
        self._trump_card = None

    @property
    def deck_type(self) -> DeckType:
        """Тип колоды."""
        return self._deck_type

    @property
    def total_cards(self) -> int:
        """Общее количество карт в колоде."""
        return self._deck_type.value

    def shuffle(self) -> None:
        """Перемешивает колоду."""
        random.shuffle(self._cards)

    def deal(self, num_players: int, cards_per_player: int = 6) -> List[List[Card]]:
        """
        Раздаёт карты игрокам.
        
        Козырь определяется ДО раздачи - открывается верхняя карта колоды,
        кладётся вниз колоды (подбрасывается), и затем выполняется раздача.
        Если все карты раздаются (колода пустая), козырь остаётся открытой картой.
        
        Args:
            num_players: Количество игроков (2-4)
            cards_per_player: Сколько карт каждому (по умолчанию 6)
            
        Returns:
            Список рук игроков, каждая рука — список карт
            
        Raises:
            ValueError: Если карт не хватает на раздачу
        """
        if num_players * cards_per_player > len(self._cards):
            raise ValueError(
                f"Недостаточно карт для раздачи: "
                f"нужно {num_players * cards_per_player}, "
                f"в колоде {len(self._cards)}"
            )

        # Определяем козырь ДО раздачи - открываем верхнюю карту
        self._trump_card = self._cards[-1]  # Берём верхнюю карту
        self._trump = self._trump_card.suit
        
        # Кладём козырную карту вниз колоды (подбрасываем)
        self._cards = [self._trump_card] + self._cards[:-1]

        hands: List[List[Card]] = [[] for _ in range(num_players)]
        
        # Раздаём по одной карте каждому по кругу (начиная с верха - теперь там не козырь)
        for i in range(cards_per_player):
            for player_idx in range(num_players):
                hands[player_idx].append(self._cards.pop())
        
        return hands

    def draw(self) -> Optional[Card]:
        """
        Берёт одну карту из колоды (снизу).
        
        Returns:
            Карта или None, если колода пуста
        """
        if not self._cards:
            return None
        return self._cards.pop(0)  # Берём снизу колоды

    def draw_cards(self, count: int) -> List[Card]:
        """
        Берёт несколько карт из колоды.
        
        Args:
            count: Сколько карт взять
            
        Returns:
            Список взятых карт (может быть меньше count, если колода закончилась)
        """
        cards: List[Card] = []
        for _ in range(count):
            card = self.draw()
            if card is None:
                break
            cards.append(card)
        return cards

    @property
    def trump(self) -> Optional[Suit]:
        """Козырная масть."""
        return self._trump

    @property
    def trump_card(self) -> Optional[Card]:
        """Карта-козырь (верхняя карта колоды)."""
        return self._trump_card

    @property
    def cards_remaining(self) -> int:
        """Сколько карт осталось в колоде."""
        return len(self._cards)

    def __len__(self) -> int:
        """Возвращает количество карт в колоде."""
        return len(self._cards)

    def __bool__(self) -> bool:
        """Проверяет, есть ли ещё карты в колоде."""
        return bool(self._cards)

    def __repr__(self) -> str:
        """Подробное представление колоды."""
        return f"Deck(cards={len(self._cards)}, trump={self._trump})"


def create_and_shuffle_deck(deck_type: DeckType = DeckType.DECK_24) -> Deck:
    """
    Создаёт и перемешивает новую колоду заданного типа.
    
    Args:
        deck_type: Тип колоды (по умолчанию DECK_24)
        
    Returns:
        Готовая к раздаче колода
    """
    deck = Deck(deck_type)
    deck.shuffle()
    return deck


def find_lowest_trump(cards: List[Card], trump: Suit) -> Optional[Card]:
    """
    Находит самый младший козырь в списке карт.
    
    Args:
        cards: Список карт для поиска
        trump: Козырная масть
        
    Returns:
        Самый младший козырь или None, если козырей нет
    """
    trumps = [c for c in cards if c.suit == trump]
    if not trumps:
        return None
    return min(trumps, key=lambda c: c.rank)