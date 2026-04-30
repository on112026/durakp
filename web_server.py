#!/usr/bin/env python3
"""
Веб-сервер для игры "Переводной Дурак"
======================================

Поддерживает:
- Одиночный режим (просмотр AI vs AI)
- Multiplayer режим с реальными игроками

Запуск:
    python web_server.py

Открыть в браузере: http://localhost:5000
"""

import sys
import os
import time
import json
import threading
from typing import Optional, List, Dict, Any

# Добавляем текущую директорию в путь для импорта
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from flask import Flask, render_template, jsonify, request, session
from flask_socketio import SocketIO, emit, join_room, leave_room, disconnect

from perevodnoy_durak.cards import Card, DeckType, Rank, Suit
from perevodnoy_durak.game_state import GamePhase, GameState
from perevodnoy_durak.player import AIPlayer, Player
from perevodnoy_durak.lobby import room_manager, RoomStatus, GameRoom


app = Flask(__name__, template_folder='templates', static_folder='static')
app.config['SECRET_KEY'] = 'durak-secret-key-change-in-production'
socketio = SocketIO(app, cors_allowed_origins="*", async_mode='threading')

# Глобальное состояние для одиночного режима
single_game_state: Optional[GameState] = None
single_game_running = False
single_game_paused = True
single_game_speed = 0.5


# ==================== HELPER FUNCTIONS ====================

def card_to_dict(card: Card, trump: Suit) -> dict:
    """Преобразует карту в словарь для JSON."""
    rank_names = {
        2: '2', 3: '3', 4: '4', 5: '5', 6: '6', 7: '7', 8: '8', 9: '9', 
        10: '10', 11: 'J', 12: 'Q', 13: 'K', 14: 'A'
    }
    return {
        'rank': card.rank.value,
        'rank_name': rank_names.get(card.rank.value, str(card.rank.value)),
        'suit': card.suit.value,
        'suit_symbol': card.suit.symbol,
        'color': card.suit.color,
        'is_trump': card.suit == trump,
        'str': str(card)
    }


def get_game_state_dict(game_state: GameState, for_player: Optional[str] = None) -> dict:
    """
    Формирует словарь состояния игры.
    
    Args:
        game_state: Объект игры
        for_player: Имя игрока для которого формируется состояние (None для наблюдателя)
        
    Returns:
        Словарь с состоянием игры
    """
    if not game_state:
        return {}
    
    print(f"[DEBUG] get_game_state_dict called for player: '{for_player}'")
    print(f"[DEBUG] Players in game: {[p.name for p in game_state.players]}")
    sys.stdout.flush()
    
    trump_data = None
    if game_state.trump:
        trump_data = {
            'suit': game_state.trump.value,
            'symbol': game_state.trump.symbol,
            'color': game_state.trump.color
        }
    
    # Формируем информацию об игроках
    players_data = []
    for i, player in enumerate(game_state.players):
        player_info = {
            'name': player.name,
            'index': i,
            'card_count': len(player.hand),
            'is_out': player.is_out,
            'is_attacker': player == game_state.attacker,
            'is_defender': player == game_state.defender,
            'is_human': player.is_human if hasattr(player, 'is_human') else False
        }
        
        # Показываем карты только текущему игроку или если игрок вышел
        if for_player == player.name or player.is_out:
            player_info['hand'] = [card_to_dict(c, game_state.trump) for c in player.hand]
            print(f"[DEBUG] Showing hand to {for_player}: {len(player.hand)} cards")
        else:
            player_info['hand'] = None
            
        players_data.append(player_info)
    
    # Определяем, чей сейчас ход
    current_player = None
    required_action = None
    
    phase = game_state.current_phase
    
    if phase == GamePhase.WAITING_FOR_ATTACK:
        if game_state.attacker:
            current_player = game_state.attacker.name
            required_action = 'attack'
    elif phase == GamePhase.ATTACK_IN_PROGRESS:
        # После атаки, пока проверяем перевод - ход защитника
        print(f"[DEBUG] ATTACK_IN_PROGRESS phase - defender: {game_state.defender}, attacker: {game_state.attacker}")
        sys.stdout.flush()
        if game_state.defender:
            current_player = game_state.defender.name
            required_action = 'transfer_or_defend'
            print(f"[DEBUG] Setting current_player to defender: {current_player}")
        else:
            print(f"[DEBUG] WARNING: defender is None!")
        sys.stdout.flush()
    elif phase == GamePhase.TRANSFER_POSSIBLE:
        if game_state.defender:
            current_player = game_state.defender.name
            required_action = 'transfer_or_defend'
    elif phase == GamePhase.BEATING_PHASE:
        if game_state.defender:
            current_player = game_state.defender.name
            required_action = 'defend'
    elif phase == GamePhase.ADDING_PHASE:
        required_action = 'add_or_pass'
        # Находим игроков, которые ещё не решили
        if hasattr(game_state, '_players_add_decision'):
            print(f"[DEBUG] ADDING_PHASE - decisions: {game_state._players_add_decision}")
            pending_players = []
            for name, decision in game_state._players_add_decision.items():
                if decision is None:
                    pending_players.append(name)
            
            if pending_players:
                # Берём первого ожидающего игрока
                current_player = pending_players[0]
                print(f"[DEBUG] Setting current_player to: {current_player} (pending: {pending_players})")
            else:
                # Все решили, но фаза ещё adding_phase - показываем "Ожидание" всем
                print(f"[DEBUG] All players decided in ADDING_PHASE, waiting for phase transition")
                current_player = "waiting"
                required_action = 'waiting'
        else:
            print(f"[DEBUG] ADDING_PHASE - no _players_add_decision attribute")
        sys.stdout.flush()
    
    # Доступные действия для текущего игрока
    available_actions = []
    if for_player and current_player == for_player:
        if required_action == 'attack':
            available_actions = get_available_attacks(game_state, for_player)
        elif required_action == 'transfer_or_defend':
            available_actions = get_available_transfers(game_state, for_player)
        elif required_action == 'defend':
            available_actions = get_available_defenses(game_state, for_player)
        elif required_action == 'add_or_pass':
            available_actions = get_available_adds(game_state, for_player)
    
    phase_names = {
        "waiting_for_attack": "Ожидание атаки",
        "attack_in_progress": "Атака в процессе",
        "transfer_possible": "Возможен перевод",
        "beating_phase": "Отбивание",
        "adding_phase": "Подкидывание",
        "round_end": "Конец кона",
        "game_over": "Игра окончена"
    }
    
    return {
        'phase': game_state.current_phase.value if game_state.current_phase else 'waiting',
        'phase_name': phase_names.get(game_state.current_phase.value if game_state.current_phase else '', 'Ожидание'),
        'trump': trump_data,
        'deck_type': game_state.deck.deck_type.value if game_state.deck else 24,
        'deck_remaining': game_state.deck.cards_remaining if game_state.deck else 0,
        'total_cards': game_state.deck.total_cards if game_state.deck else 24,
        'players': players_data,
        'attacking_cards': [card_to_dict(c, game_state.trump) for c in game_state.attacking_cards],
        'beaten_pairs': [
            {
                'attack': card_to_dict(a, game_state.trump),
                'cover': card_to_dict(c, game_state.trump)
            }
            for a, c in game_state.beaten_pairs
        ],
        'available_ranks': [r.value for r in game_state.available_ranks],
        'current_player': current_player,
        'required_action': required_action,
        'available_actions': available_actions,
        'transfer_chain': [p.name for p in game_state._current_transfer_chain] if hasattr(game_state, '_current_transfer_chain') else [],
        'is_game_over': game_state.is_game_over(),
        'for_player': for_player
    }


def get_available_attacks(game_state: GameState, player_name: str) -> List[dict]:
    """Возвращает доступные атаки для игрока."""
    player = next((p for p in game_state.players if p.name == player_name), None)
    if not player or player != game_state.attacker:
        return []
    
    # Группируем карты по рангам
    from collections import defaultdict
    rank_groups = defaultdict(list)
    for card in player.hand:
        rank_groups[card.rank].append(card)
    
    # Формируем варианты атак
    attacks = []
    max_cards = len(player.hand)
    if game_state.defender:
        max_cards = min(max_cards, len(game_state.defender.hand))
    
    for rank, cards in rank_groups.items():
        # Можем атаковать всеми картами этого ранга (но не больше max_cards)
        available = cards[:max_cards]
        if available:
            attacks.append({
                'type': 'attack',
                'cards': [card_to_dict(c, game_state.trump) for c in available],
                'rank': rank.value,
                'description': f"Атаковать {', '.join(str(c) for c in available)}"
            })
    
    return attacks


def get_available_transfers(game_state: GameState, player_name: str) -> List[dict]:
    """Возвращает доступные переводы для игрока."""
    player = next((p for p in game_state.players if p.name == player_name), None)
    if not player or player != game_state.defender:
        return []
    
    if not game_state.attacking_cards:
        return []
    
    attack_rank = game_state.attacking_cards[0].rank
    same_rank_cards = player.has_rank(attack_rank)
    
    actions = []
    
    # Вариант: перевести
    for card in same_rank_cards:
        actions.append({
            'type': 'transfer',
            'card': card_to_dict(card, game_state.trump),
            'description': f"Перевести {card}"
        })
    
    # Вариант: отбиваться
    actions.append({
        'type': 'defend',
        'description': 'Отбиваться'
    })
    
    return actions


def get_available_defenses(game_state: GameState, player_name: str) -> List[dict]:
    """Возвращает доступные отбивания для игрока."""
    player = next((p for p in game_state.players if p.name == player_name), None)
    if not player or player != game_state.defender:
        return []
    
    actions = []
    
    # Для каждой атакующей карты находим возможные покрытия
    for attack_card in game_state.attacking_cards:
        possible_covers = [
            c for c in player.hand 
            if c.beats(attack_card, game_state.trump)
        ]
        
        for cover_card in possible_covers:
            actions.append({
                'type': 'defense',
                'attack_card': card_to_dict(attack_card, game_state.trump),
                'cover_card': card_to_dict(cover_card, game_state.trump),
                'description': f"Покрыть {attack_card} картой {cover_card}"
            })
    
    # Вариант: взять карты
    actions.append({
        'type': 'take',
        'description': 'Взять все карты'
    })
    
    return actions


def get_available_adds(game_state: GameState, player_name: str) -> List[dict]:
    """Возвращает доступные подкидывания для игрока."""
    player = next((p for p in game_state.players if p.name == player_name), None)
    if not player or player == game_state.defender:
        return []
    
    # Проверяем, может ли игрок подкинуть
    if not game_state.can_player_add(player):
        return [{'type': 'pass', 'description': 'Пас'}]
    
    # Находим подходящие карты
    can_add = [c for c in player.hand if c.rank in game_state.available_ranks]
    max_add = min(len(can_add), game_state.get_defender_card_limit())
    
    if max_add <= 0:
        return [{'type': 'pass', 'description': 'Пас'}]
    
    actions = []
    
    # Варианты подкидывания (по одной карте, парам и т.д.)
    for i in range(1, max_add + 1):
        cards = can_add[:i]
        actions.append({
            'type': 'add',
            'cards': [card_to_dict(c, game_state.trump) for c in cards],
            'description': f"Подкинуть {', '.join(str(c) for c in cards)}"
        })
    
    # Вариант паса
    actions.append({
        'type': 'pass',
        'description': 'Пас'
    })
    
    return actions


# ==================== SINGLE PLAYER MODE ====================

class SingleGameController:
    """Контроллер для одиночного режима (AI vs AI)."""
    
    def __init__(self, num_players: int = 4, deck_type: DeckType = DeckType.DECK_24, 
                 trumps_on_right: bool = False):
        self.num_players = num_players
        self.deck_type = deck_type
        self.trumps_on_right = trumps_on_right
        self.game_state: Optional[GameState] = None
        
    def new_game(self, num_players: Optional[int] = None, deck_type: Optional[DeckType] = None,
                 trumps_on_right: bool = False):
        """Создаёт новую игру."""
        global single_game_state
        
        if num_players is not None:
            self.num_players = num_players
        if deck_type is not None:
            self.deck_type = deck_type
        self.trumps_on_right = trumps_on_right
            
        player_names = [f"Игрок {i+1}" for i in range(self.num_players)]
        self.game_state = GameState(player_names, human_player_index=-1, 
                                     deck_type=self.deck_type, 
                                     trumps_on_right=trumps_on_right)
        single_game_state = self.game_state
        
    def step(self):
        """Делает один шаг игры."""
        if not self.game_state or self.game_state.is_game_over():
            return False
            
        self._process_turn()
        return not self.game_state.is_game_over()
        
    def _process_turn(self):
        """Обрабатывает один игровой ход."""
        if not self.game_state:
            return
            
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
            
    def _process_attack_phase(self):
        """Атака."""
        attacker = self.game_state.attacker
        if not attacker or not isinstance(attacker, AIPlayer):
            return
            
        cards = attacker.get_action(self.game_state, 'attack')
        if cards:
            self.game_state.make_attack(cards)
            
    def _process_transfer_check(self):
        """Проверка перевода."""
        defender = self.game_state.defender
        if not defender:
            self.game_state.decline_transfer()
            return
            
        attack_rank = self.game_state.attacking_cards[0].rank if self.game_state.attacking_cards else None
        same_rank = defender.has_rank(attack_rank) if attack_rank else []
        
        can_transfer = len(same_rank) > 0
        if can_transfer:
            next_player = self.game_state.get_next_active_player(defender)
            if next_player:
                future_count = len(self.game_state.attacking_cards) + 1
                if len(next_player.hand) < future_count:
                    can_transfer = False
                    
        if can_transfer:
            self.game_state._set_phase(GamePhase.TRANSFER_POSSIBLE)
        else:
            self.game_state.decline_transfer()
            
    def _process_transfer_phase(self):
        """Фаза перевода."""
        defender = self.game_state.defender
        if not defender or not isinstance(defender, AIPlayer):
            return
            
        attack_rank = self.game_state.attacking_cards[0].rank if self.game_state.attacking_cards else None
        card = defender.get_action(self.game_state, 'transfer', attack_rank=attack_rank)
        
        if card:
            if not self.game_state.attempt_transfer(card):
                self.game_state.decline_transfer()
        else:
            self.game_state.decline_transfer()
            
    def _process_beating_phase(self):
        """Отбивание."""
        defender = self.game_state.defender
        if not defender or defender.is_out:
            self.game_state.finish_defense()
            return
            
        if not isinstance(defender, AIPlayer):
            return
            
        if not self.game_state.attacking_cards:
            self._start_adding_phase()
            return
            
        can_defend = True
        temp_hand = defender.hand.copy()
        
        for attack_card in self.game_state.attacking_cards:
            candidates = [c for c in temp_hand if c.beats(attack_card, self.game_state.trump)]
            if not candidates:
                can_defend = False
                break
            min_card = min(candidates, key=lambda c: c.rank.value)
            temp_hand.remove(min_card)
            
        if not can_defend:
            self.game_state.decline_defense()
            return
            
        while self.game_state.attacking_cards:
            attack_card = self.game_state.attacking_cards[0]
            candidates = [c for c in defender.hand if c.beats(attack_card, self.game_state.trump)]
            cover_card = min(candidates, key=lambda c: c.rank.value)
            self.game_state.make_defense(attack_card, cover_card)
        
        self._start_adding_phase()
        
    def _start_adding_phase(self):
        """Инициализирует фазу подкидывания."""
        self.game_state.update_players_available_to_add()
        
        if not self.game_state._players_available_to_add:
            self.game_state.finish_defense()
            return
        
        has_anyone_cards = False
        for player in self.game_state.players:
            if player.name in self.game_state._players_available_to_add:
                if self.game_state.can_player_add(player):
                    has_anyone_cards = True
                    break
        
        if not has_anyone_cards:
            self.game_state.finish_defense()
            return
        
        self.game_state.reset_player_decisions()
        self.game_state._set_phase(GamePhase.ADDING_PHASE)
        
    def _process_adding_phase(self):
        """Обрабатывает фазу подкидывания."""
        if not self.game_state.defender or self.game_state.defender.is_out:
            self.game_state.finish_defense()
            return
        
        max_add_limit = self.game_state.get_defender_card_limit()
        if max_add_limit <= 0:
            self.game_state.finish_defense()
            return
        
        if not self.game_state._players_available_to_add:
            self.game_state.finish_defense()
            return
        
        if self.game_state.all_players_passed():
            self.game_state.finish_defense()
            return
        
        pending_players = self.game_state.get_players_with_decision(None)
        
        if not pending_players:
            want_to_add = self.game_state.get_players_with_decision(True)
            
            if not want_to_add:
                self.game_state.finish_defense()
                return
            
            player = want_to_add[0]
            self._handle_player_adding(player)
            return
        
        player = pending_players[0]
        
        if not self.game_state.can_player_add(player):
            self.game_state.set_player_decision(player, False)
            return
        
        if isinstance(player, AIPlayer):
            wants_to_add = self._ai_decide_add(player)
            self.game_state.set_player_decision(player, wants_to_add)
            
            if wants_to_add:
                self._handle_player_adding(player)
                return
    
    def _ai_decide_add(self, player: AIPlayer) -> bool:
        """AI решает, хочет ли он подкинуть карты."""
        cards = player.get_action(
            self.game_state,
            'add_cards',
            available_ranks=self.game_state.available_ranks,
            max_cards=self.game_state.get_defender_card_limit()
        )
        return len(cards) > 0

    def _handle_player_adding(self, player: Player) -> None:
        """Обрабатывает подкидывание карт игроком."""
        if isinstance(player, AIPlayer):
            self._ai_add_cards(player)
        self.game_state._set_phase(GamePhase.BEATING_PHASE)

    def _ai_add_cards(self, player: AIPlayer) -> None:
        """AI выбирает и подкидывает карты."""
        cards = player.get_action(
            self.game_state,
            'add_cards',
            available_ranks=self.game_state.available_ranks,
            max_cards=self.game_state.get_defender_card_limit()
        )
        if cards:
            self.game_state.add_cards_from_player(player, cards)
        
    def _process_round_end(self):
        """Конец кона."""
        self.game_state.end_round()


# Глобальный контроллер одиночной игры
single_controller = SingleGameController(num_players=4)


# ==================== MULTIPLAYER GAME LOGIC ====================

def process_multiplayer_turn(room: GameRoom):
    """
    Обрабатывает ход в multiplayer режиме.
    Если текущий игрок - бот, делает его ход автоматически.
    """
    if not room or not room.game_state:
        return
    
    game_state = room.game_state
    phase = game_state.current_phase
    
    print(f"[PROCESS] Phase: {phase}, checking for AI turn")
    
    # Обрабатываем фазы, которые требуют автоматической обработки
    if phase == GamePhase.ATTACK_IN_PROGRESS:
        # После атаки нужно проверить перевод
        print("[PROCESS] Attack in progress, checking transfer...")
        # Проверяем, может ли защитник перевести
        if game_state.defender and isinstance(game_state.defender, AIPlayer):
            attack_rank = game_state.attacking_cards[0].rank if game_state.attacking_cards else None
            same_rank = game_state.defender.has_rank(attack_rank)
            
            can_transfer = len(same_rank) > 0
            if can_transfer:
                next_player = game_state.get_next_active_player(game_state.defender)
                if next_player:
                    future_count = len(game_state.attacking_cards) + 1
                    if len(next_player.hand) < future_count:
                        can_transfer = False
            
            if can_transfer:
                game_state._set_phase(GamePhase.TRANSFER_POSSIBLE)
            else:
                game_state.decline_transfer()  # Это перейдёт к BEATING_PHASE
        else:
            # Human defender - оставляем как есть
            pass
    
    elif phase == GamePhase.ROUND_END:
        # Нужно завершить кон и перейти к следующему
        if game_state.is_game_over():
            print("[PROCESS] Game over!")
            return
        
        print("[PROCESS] Ending round...")
        game_state.end_round()
        
        # Отправляем обновление
        for socket_id, rp in room.players.items():
            if rp.connected:
                state = get_game_state_dict(room.game_state, rp.name)
                socketio.emit('game_state', state, room=socket_id)
        
        # Продолжаем если следующий игрок - бот
        socketio.start_background_task(process_multiplayer_turn, room)
        return
    
    # Проверяем, не AI ли сейчас ходит
    current_player = None
    
    if phase == GamePhase.WAITING_FOR_ATTACK:
        current_player = game_state.attacker
    elif phase == GamePhase.ATTACK_IN_PROGRESS:
        current_player = game_state.defender
    elif phase == GamePhase.TRANSFER_POSSIBLE:
        current_player = game_state.defender
    elif phase == GamePhase.BEATING_PHASE:
        current_player = game_state.defender
    elif phase == GamePhase.ADDING_PHASE:
        # Находим AI-игроков с ожидающими решениями (а не просто первого ожидающего)
        if hasattr(game_state, '_players_add_decision'):
            pending_ai_players = [
                next((p for p in game_state.players if p.name == name), None)
                for name, decision in game_state._players_add_decision.items()
                if decision is None  # Ожидает решения
            ]
            # Фильтруем только AI (и исключаем None)
            pending_ai_players = [p for p in pending_ai_players
                                  if p and isinstance(p, AIPlayer)]

            if pending_ai_players:
                current_player = pending_ai_players[0]
                print(f"[PROCESS] Found AI players waiting in ADDING_PHASE: {[p.name for p in pending_ai_players]}")
            else:
                # Проверяем, все ли пасовали
                if game_state.all_players_passed():
                    print(f"[PROCESS] All players passed in ADDING_PHASE, calling finish_defense()")
                    game_state.finish_defense()
                    # Отправляем обновлённое состояние всем игрокам
                    for socket_id, rp in room.players.items():
                        if rp.connected:
                            state = get_game_state_dict(room.game_state, rp.name)
                            socketio.emit('game_state', state, room=socket_id)
                    # После finish_defense фаза может измениться, продолжаем обработку
                    socketio.start_background_task(process_multiplayer_turn, room)
                    return
                current_player = None  # Все ожидающие - люди, ждём их действий
                print(f"[PROCESS] No AI players waiting in ADDING_PHASE, waiting for human decisions")
    
    # Если текущий игрок - бот, делаем его ход
    if current_player and isinstance(current_player, AIPlayer):
        print(f"[PROCESS] AI player {current_player.name} turn")
        socketio.sleep(0.5)  # Небольшая задержка для наглядности
        
        # Сохраняем фазу до хода AI
        phase_before = game_state.current_phase
        print(f"[PROCESS] Phase before AI turn: {phase_before}")
        
        _process_ai_turn(room, current_player)
        
        # Проверяем, изменилась ли фаза после хода AI
        phase_after = game_state.current_phase
        if phase_after != phase_before:
            print(f"[PROCESS] Phase changed: {phase_before} -> {phase_after}, will continue processing")
        
        # Отправляем обновление всем игрокам
        for socket_id, rp in room.players.items():
            if rp.connected:
                state = get_game_state_dict(room.game_state, rp.name)
                socketio.emit('game_state', state, room=socket_id)
        
        # Продолжаем обработку если снова бот или нужна авто-обработка фазы
        socketio.start_background_task(process_multiplayer_turn, room)


def _process_ai_turn(room: GameRoom, ai_player: AIPlayer):
    """Обрабатывает ход AI в multiplayer режиме."""
    game_state = room.game_state
    phase = game_state.current_phase
    
    print(f"[AI] Processing turn for {ai_player.name}, phase: {phase}")
    
    if phase == GamePhase.WAITING_FOR_ATTACK:
        cards = ai_player.get_action(game_state, 'attack')
        if cards:
            game_state.make_attack(cards)
        # После атаки идёт автоматический переход к transfer/beating через фазовую логику
        
    elif phase == GamePhase.ATTACK_IN_PROGRESS:
        # Защитник решает - переводить или отбиваться
        print(f"[AI] Defender {ai_player.name} deciding in ATTACK_IN_PROGRESS")
        attack_rank = game_state.attacking_cards[0].rank if game_state.attacking_cards else None
        same_rank = ai_player.has_rank(attack_rank)
        
        # Проверяем, может ли перевести
        can_transfer = len(same_rank) > 0
        if can_transfer:
            next_player = game_state.get_next_active_player(ai_player)
            if next_player:
                future_count = len(game_state.attacking_cards) + 1
                if len(next_player.hand) < future_count:
                    can_transfer = False
        
        if can_transfer:
            # Пробуем перевести
            card = ai_player.get_action(game_state, 'transfer', attack_rank=attack_rank)
            if card:
                # Сначала переводим фазу в TRANSFER_POSSIBLE
                game_state._set_phase(GamePhase.TRANSFER_POSSIBLE)
                if game_state.attempt_transfer(card):
                    print(f"[AI] Transfer successful")
                else:
                    game_state.decline_transfer()
            else:
                game_state.decline_transfer()
        else:
            # Не можем/не хотим переводить - отбиваемся
            game_state.decline_transfer()
        
    elif phase == GamePhase.TRANSFER_POSSIBLE:
        attack_rank = game_state.attacking_cards[0].rank if game_state.attacking_cards else None
        card = ai_player.get_action(game_state, 'transfer', attack_rank=attack_rank)
        
        if card:
            if not game_state.attempt_transfer(card):
                game_state.decline_transfer()
        else:
            game_state.decline_transfer()
            
    elif phase == GamePhase.BEATING_PHASE:
        # Проверяем, можем ли отбиться
        can_defend = True
        temp_hand = ai_player.hand.copy()
        
        for attack_card in game_state.attacking_cards:
            candidates = [c for c in temp_hand if c.beats(attack_card, game_state.trump)]
            if not candidates:
                can_defend = False
                break
            min_card = min(candidates, key=lambda c: c.rank.value)
            temp_hand.remove(min_card)
        
        if not can_defend:
            game_state.decline_defense()
            return
        
        # Отбиваемся по одной карте
        if game_state.attacking_cards:
            attack_card = game_state.attacking_cards[0]
            candidates = [c for c in ai_player.hand if c.beats(attack_card, game_state.trump)]
            cover_card = min(candidates, key=lambda c: c.rank.value)
            game_state.make_defense(attack_card, cover_card)
        
        # Если ещё остались неотбитые карты - остаёмся в BEATING_PHASE
        if not game_state.attacking_cards:
            # Все отбиты - переходим к подкидыванию
            game_state.update_players_available_to_add()
            if game_state._players_available_to_add:
                game_state.reset_player_decisions()
                game_state._set_phase(GamePhase.ADDING_PHASE)
            else:
                game_state.finish_defense()
            
    elif phase == GamePhase.ADDING_PHASE:
        # AI решает, подкидывать ли
        # Проверяем, может ли AI вообще подкидывать (не защитник ли он)
        if ai_player == game_state.defender:
            # Защитник не может подкидывать - сразу пас
            game_state.set_player_decision(ai_player, False)
            # Проверяем, все ли пасовали
            if game_state.all_players_passed():
                game_state.finish_defense()
            return
        
        # Проверяем, есть ли у AI карты для подкидывания
        if not game_state.can_player_add(ai_player):
            # AI не может подкинуть - пас
            game_state.set_player_decision(ai_player, False)
            # Проверяем, все ли пасовали
            if game_state.all_players_passed():
                game_state.finish_defense()
            return
        
        cards = ai_player.get_action(
            game_state,
            'add_cards',
            available_ranks=game_state.available_ranks,
            max_cards=game_state.get_defender_card_limit()
        )
        
        if cards:
            # Валидация карт перед добавлением
            valid_cards = [c for c in cards if c.rank in game_state.available_ranks and ai_player.has_card(c)]
            if valid_cards:
                game_state.add_cards_from_player(ai_player, valid_cards)
                # После подкидывания - отбивание
                game_state._set_phase(GamePhase.BEATING_PHASE)
            else:
                # Нет валидных карт для подкидывания
                game_state.set_player_decision(ai_player, False)
                if game_state.all_players_passed():
                    game_state.finish_defense()
        else:
            game_state.set_player_decision(ai_player, False)
            
            # Проверяем, все ли пасовали
            if game_state.all_players_passed():
                game_state.finish_defense()
    
    elif phase == GamePhase.ROUND_END:
        game_state.end_round()
        # После end_round фаза автоматически станет WAITING_FOR_ATTACK если игра не окончена


def handle_player_action(room: GameRoom, socket_id: str, action_data: dict) -> tuple:
    """
    Обрабатывает действие реального игрока.
    
    Returns:
        (success: bool, message: str)
    """
    game_state = room.game_state
    if not game_state:
        return False, "Игра не началась"
    
    player = room.players.get(socket_id)
    if not player or player.player_index < 0:
        return False, "Вы не в игре"
    
    game_player = game_state.players[player.player_index]
    action = action_data.get('action')
    
    # Проверяем, что сейчас ход этого игрока
    phase = game_state.current_phase
    
    # === АТАКА ===
    if phase == GamePhase.WAITING_FOR_ATTACK and action == 'attack':
        if game_player != game_state.attacker:
            return False, "Сейчас не ваш ход для атаки"
        
        card_indices = action_data.get('card_indices', [])
        if not card_indices:
            return False, "Выберите карты для атаки"
        
        try:
            cards = [game_player.hand[i] for i in card_indices]
            success = game_state.make_attack(cards)
            if success:
                return True, "Атака выполнена"
            return False, "Не удалось выполнить атаку"
        except (IndexError, ValueError) as e:
            return False, f"Неверный выбор карт: {e}"
    
    # === ПЕРЕВОД (в фазе ATTACK_IN_PROGRESS или TRANSFER_POSSIBLE) ===
    elif action == 'transfer':
        # Разрешаем перевод в обеих фазах
        if phase not in [GamePhase.ATTACK_IN_PROGRESS, GamePhase.TRANSFER_POSSIBLE]:
            return False, "Сейчас нельзя переводить"
        
        if game_player != game_state.defender:
            return False, "Только защитник может переводить"
        
        card_index = action_data.get('card_index', -1)
        if card_index < 0:
            return False, "Выберите карту для перевода"
        
        try:
            card = game_player.hand[card_index]
            
            # Если мы в ATTACK_IN_PROGRESS, сначала переводим фазу
            if phase == GamePhase.ATTACK_IN_PROGRESS:
                # Проверяем что карта того же ранга
                if game_state.attacking_cards:
                    attack_rank = game_state.attacking_cards[0].rank
                    if card.rank != attack_rank:
                        return False, "Можно переводить только картой того же ранга"
                    
                    # Переводим фазу в TRANSFER_POSSIBLE
                    game_state._set_phase(GamePhase.TRANSFER_POSSIBLE)
            
            success = game_state.attempt_transfer(card)
            if success:
                return True, "Атака переведена"
            return False, "Не удалось перевести атаку"
        except (IndexError, ValueError) as e:
            return False, f"Неверный выбор карты: {e}"
    
    # === ОТКАЗ ОТ ПЕРЕВОДА / РЕШЕНИЕ ОТБИВАТЬСЯ ===
    elif action == 'defend' and phase in [GamePhase.ATTACK_IN_PROGRESS, GamePhase.TRANSFER_POSSIBLE]:
        if game_player != game_state.defender:
            return False, "Сейчас не ваш ход"
        
        game_state.decline_transfer()
        return True, "Вы решили отбиваться"
    
    # === ЗАЩИТА ===
    elif phase == GamePhase.BEATING_PHASE and action == 'defend':
        if game_player != game_state.defender:
            return False, "Сейчас не ваш ход для защиты"
        
        attack_idx = action_data.get('attack_index', -1)
        cover_idx = action_data.get('cover_index', -1)
        
        if attack_idx < 0 or cover_idx < 0:
            return False, "Выберите атакующую карту и карту для покрытия"
        
        try:
            attack_card = game_state.attacking_cards[attack_idx]
            cover_card = game_player.hand[cover_idx]
            
            success = game_state.make_defense(attack_card, cover_card)
            if success:
                # Check if all cards beaten
                if not game_state.attacking_cards:
                    # All cards beaten - transition to adding or end round
                    game_state.update_players_available_to_add()
                    if game_state._players_available_to_add:
                        game_state.reset_player_decisions()
                        game_state._set_phase(GamePhase.ADDING_PHASE)
                    else:
                        game_state.finish_defense()
                return True, "Карта отбита"
            return False, "Не удалось отбить карту"
        except (IndexError, ValueError) as e:
            return False, f"Неверный выбор: {e}"
    
    # === ВЗЯТИЕ КАРТ ===
    elif phase == GamePhase.BEATING_PHASE and action == 'take':
        if game_player != game_state.defender:
            return False, "Только защитник может брать карты"
        
        game_state.decline_defense()
        return True, "Вы решили взять карты"
    
    # === ПОДКИДЫВАНИЕ ===
    elif phase == GamePhase.ADDING_PHASE and action == 'add':
        card_indices = action_data.get('card_indices', [])
        if not card_indices:
            return False, "Выберите карты для подкидывания"
        
        try:
            cards = [game_player.hand[i] for i in card_indices]
            success = game_state.add_cards_from_player(game_player, cards)
            if success:
                # После подкидывания - отбивание
                game_state._set_phase(GamePhase.BEATING_PHASE)
                return True, "Карты подкинуты"
            return False, "Не удалось подкинуть карты"
        except (IndexError, ValueError) as e:
            return False, f"Неверный выбор: {e}"
    
    # === ПАС ===
    elif phase == GamePhase.ADDING_PHASE and action == 'pass':
        game_state.set_player_decision(game_player, False)
        
        # Проверяем, все ли пасовали
        if game_state.all_players_passed():
            game_state.finish_defense()
        
        return True, "Пас"
    
    return False, "Неверное действие для текущей фазы"


# ==================== ROUTES ====================

@app.route('/')
def index():
    """Главная страница."""
    return render_template('index.html')


@app.route('/debug')
def debug():
    """Debug страница."""
    return render_template('debug.html')


@app.route('/api/settings')
def get_settings():
    """API: получить доступные настройки."""
    return jsonify({
        'deck_types': [
            {'value': 24, 'name': '24 карты', 'description': '9, 10, J, Q, K, A', 'max_players': 4},
            {'value': 36, 'name': '36 карт', 'description': '6, 7, 8, 9, 10, J, Q, K, A', 'max_players': 6},
            {'value': 52, 'name': '52 карты', 'description': '2-10, J, Q, K, A', 'max_players': 6}
        ]
    })


# ==================== SINGLE PLAYER API ====================

@app.route('/api/single/state')
def get_single_state():
    """API: получить состояние одиночной игры."""
    if single_controller.game_state:
        return jsonify(get_game_state_dict(single_controller.game_state))
    return jsonify({})


@app.route('/api/single/new_game', methods=['POST'])
def single_new_game():
    """API: начать новую одиночную игру."""
    global single_game_running, single_game_paused
    
    data = request.get_json() or {}
    
    num_players = data.get('num_players', 4)
    deck_type_value = data.get('deck_type', 24)
    trumps_on_right = data.get('trumps_on_right', False)
    
    try:
        deck_type = DeckType(deck_type_value)
        
        if deck_type == DeckType.DECK_24:
            num_players = max(2, min(4, num_players))
        else:
            num_players = max(2, min(6, num_players))
            
    except ValueError:
        deck_type = DeckType.DECK_24
        num_players = 4
    
    single_game_running = False
    single_game_paused = True
    single_controller.new_game(num_players=num_players, deck_type=deck_type, 
                                trumps_on_right=trumps_on_right)
    
    return jsonify({
        'status': 'ok',
        'num_players': num_players,
        'deck_type': deck_type.value,
        'trumps_on_right': trumps_on_right
    })


@app.route('/api/single/step', methods=['POST'])
def single_step():
    """API: сделать один шаг."""
    single_controller.step()
    return jsonify({'status': 'ok'})


@app.route('/api/single/auto', methods=['POST'])
def single_auto():
    """API: запустить авто-игру."""
    global single_game_running, single_game_paused
    
    def run_auto():
        global single_game_running
        single_game_running = True
        single_game_paused = False
        
        while single_game_running and not single_game_paused:
            if not single_controller.step():
                single_game_running = False
                socketio.emit('single_game_over', {
                    'loser': single_controller.game_state.get_winner().name if single_controller.game_state else None
                }, broadcast=True)
                break
            
            socketio.emit('single_state', get_game_state_dict(single_controller.game_state), broadcast=True)
            socketio.sleep(single_game_speed)
    
    socketio.start_background_task(run_auto)
    return jsonify({'status': 'ok'})


@app.route('/api/single/pause', methods=['POST'])
def single_pause():
    """API: пауза."""
    global single_game_paused
    single_game_paused = True
    return jsonify({'status': 'ok'})


@app.route('/api/single/speed', methods=['POST'])
def single_set_speed():
    """API: установить скорость."""
    global single_game_speed
    data = request.get_json() or {}
    single_game_speed = data.get('speed', 1.5)
    return jsonify({'status': 'ok', 'speed': single_game_speed})


# ==================== MULTIPLAYER API ====================

@app.route('/api/rooms', methods=['GET'])
def list_rooms():
    """API: получить список доступных комнат."""
    return jsonify(room_manager.list_rooms())


@app.route('/api/rooms', methods=['POST'])
def create_room():
    """API: создать новую комнату."""
    data = request.get_json() or {}
    
    # Получаем socket_id из заголовка или тела запроса
    socket_id = data.get('socket_id') or request.headers.get('X-Socket-ID')
    
    if not socket_id:
        return jsonify({'status': 'error', 'message': 'Socket ID required'}), 400
    
    name = data.get('name', f'Комната {socket_id[:6]}')
    deck_type_value = data.get('deck_type', 24)
    max_players = data.get('max_players', 4)
    max_human_players = data.get('max_human_players', 4)
    
    try:
        deck_type = DeckType(deck_type_value)
    except ValueError:
        deck_type = DeckType.DECK_24
    
    # Проверяем лимиты
    if deck_type == DeckType.DECK_24:
        max_players = max(2, min(4, max_players))
    else:
        max_players = max(2, min(6, max_players))
    
    max_human_players = max(2, min(max_human_players, max_players))
    
    room = room_manager.create_room(socket_id, name, deck_type, max_players, max_human_players)
    
    return jsonify({
        'status': 'ok',
        'room': room.to_dict()
    })


@app.route('/api/rooms/<room_id>', methods=['GET'])
def get_room(room_id):
    """API: получить информацию о комнате."""
    room = room_manager.get_room(room_id)
    if not room:
        return jsonify({'status': 'error', 'message': 'Room not found'}), 404
    
    return jsonify({
        'status': 'ok',
        'room': room.to_dict()
    })


@app.route('/api/rooms/<room_id>/start', methods=['POST'])
def start_game(room_id):
    """API: начать игру в комнате."""
    room = room_manager.get_room(room_id)
    if not room:
        return jsonify({'status': 'error', 'message': 'Room not found'}), 404
    
    data = request.get_json() or {}
    socket_id = data.get('socket_id')
    
    # Проверяем, что запрос от создателя
    if socket_id != room.creator_id:
        return jsonify({'status': 'error', 'message': 'Only creator can start'}), 403
    
    if not room.can_start():
        return jsonify({'status': 'error', 'message': 'Cannot start game'}), 400
    
    game_state = room.start_game()
    if not game_state:
        return jsonify({'status': 'error', 'message': 'Failed to start game'}), 400
    
    # Отправляем начальное состояние всем игрокам
    for sid, rp in room.players.items():
        if rp.connected:
            state = get_game_state_dict(game_state, rp.name)
            socketio.emit('game_started', {
                'room': room.to_dict(),
                'state': state
            }, room=sid)
    
    # Запускаем обработку ходов
    socketio.start_background_task(process_multiplayer_turn, room)
    
    return jsonify({
        'status': 'ok',
        'room': room.to_dict()
    })


# ==================== SOCKET.IO EVENTS ====================

@socketio.on('connect')
def handle_connect():
    """Обработка подключения клиента."""
    print(f'Client connected: {request.sid}')
    emit('connected', {'socket_id': request.sid})


@socketio.on('disconnect')
def handle_disconnect():
    """Обработка отключения клиента."""
    print(f'Client disconnected: {request.sid}')
    
    # Удаляем из комнаты если был
    room = room_manager.leave_room(request.sid)
    if room:
        # Уведомляем остальных
        for sid in room.players:
            socketio.emit('player_left', {
                'socket_id': request.sid,
                'room': room.to_dict()
            }, room=sid)


@socketio.on('join_room')
def on_join_room(data):
    """Игрок присоединяется к комнате."""
    room_id = data.get('room_id')
    player_name = data.get('player_name', f'Игрок {request.sid[:6]}')
    
    if not room_id:
        emit('error', {'message': 'Room ID required'})
        return
    
    room = room_manager.join_room(room_id, request.sid, player_name)
    
    if not room:
        emit('error', {'message': 'Cannot join room'})
        return
    
    join_room(room_id)
    
    # Уведомляем всех в комнате
    for sid in room.players:
        socketio.emit('player_joined', {
            'socket_id': request.sid,
            'name': player_name,
            'room': room.to_dict()
        }, room=sid)
    
    emit('joined_room', {
        'room': room.to_dict(),
        'your_socket_id': request.sid
    })


@socketio.on('create_room')
def on_create_room(data):
    """Игрок создаёт комнату."""
    name = data.get('name', f'Комната {request.sid[:6]}')
    deck_type = data.get('deck_type', 24)
    max_players = data.get('max_players', 4)
    max_human_players = data.get('max_human_players', 4)
    player_name = data.get('player_name', 'Игрок')
    trumps_on_right = data.get('trumps_on_right', False)
    
    print(f"[CREATE_ROOM] Player {player_name} (sid: {request.sid[:6]}) creating room, trumps_on_right: {trumps_on_right}")
    sys.stdout.flush()
    
    try:
        deck_type = DeckType(deck_type)
    except ValueError:
        deck_type = DeckType.DECK_24
    
    room = room_manager.create_room(request.sid, name, deck_type, max_players, max_human_players, 
                                    player_name, trumps_on_right=trumps_on_right)
    
    join_room(room.id)
    
    emit('room_created', {
        'room': room.to_dict(),
        'your_socket_id': request.sid
    })


@socketio.on('leave_room')
def on_leave_room(data):
    """Игрок покидает комнату."""
    room = room_manager.leave_room(request.sid)
    
    if room:
        leave_room(room.id)
        
        # Уведомляем остальных
        for sid in room.players:
            socketio.emit('player_left', {
                'socket_id': request.sid,
                'room': room.to_dict()
            }, room=sid)
    
    emit('left_room', {})


@socketio.on('player_ready')
def on_player_ready(data):
    """Игрок готов к игре."""
    room = room_manager.get_room_by_socket(request.sid)
    if not room:
        emit('error', {'message': 'Not in room'})
        return
    
    ready = data.get('ready', True)
    room.set_player_ready(request.sid, ready)
    
    # Уведомляем всех в комнате
    for sid in room.players:
        socketio.emit('player_ready_changed', {
            'socket_id': request.sid,
            'ready': ready,
            'room': room.to_dict()
        }, room=sid)


@socketio.on('start_game')
def on_start_game(data):
    """Создатель запускает игру."""
    room = room_manager.get_room_by_socket(request.sid)
    if not room:
        emit('error', {'message': 'Not in room'})
        return
    
    if request.sid != room.creator_id:
        emit('error', {'message': 'Only creator can start'})
        return
    
    if not room.can_start():
        emit('error', {'message': 'Cannot start game'})
        return
    
    print(f"[START_GAME] Starting game for room {room.id}")
    print(f"[START_GAME] Room players: {[(sid[:6], rp.name) for sid, rp in room.players.items()]}")
    sys.stdout.flush()
    
    game_state = room.start_game()
    if not game_state:
        emit('error', {'message': 'Failed to start game'})
        return
    
    print(f"[START_GAME] Game started, sending state to players...")
    
    # Уведомляем всех о начале игры
    for sid, rp in room.players.items():
        if rp.connected:
            print(f"[START_GAME] Sending state to {rp.name} (sid: {sid[:6]})")
            sys.stdout.flush()
            state = get_game_state_dict(game_state, rp.name)
            socketio.emit('game_started', {
                'room': room.to_dict(),
                'state': state
            }, room=sid)
    
    # Запускаем обработку ходов
    socketio.start_background_task(process_multiplayer_turn, room)


@socketio.on('player_action')
def on_player_action(data):
    """Игрок совершает действие."""
    room = room_manager.get_room_by_socket(request.sid)
    if not room:
        emit('error', {'message': 'Not in room'})
        return
    
    if not room.game_state:
        emit('error', {'message': 'Game not started'})
        return
    
    print(f"[ACTION] Player action from {request.sid}: {data.get('action')}")
    
    # Обрабатываем действие
    success, message = handle_player_action(room, request.sid, data)
    
    if success:
        print(f"[ACTION] Success: {message}")
        # Отправляем обновление всем игрокам
        for sid, rp in room.players.items():
            if rp.connected:
                state = get_game_state_dict(room.game_state, rp.name)
                socketio.emit('game_state', state, room=sid)
        
        emit('action_success', {'message': message})
        
        # ВАЖНО: Запускаем обработку AI ходов
        socketio.start_background_task(process_multiplayer_turn, room)
    else:
        print(f"[ACTION] Error: {message}")
        emit('action_error', {'message': message})


@socketio.on('get_game_state')
def on_get_game_state(data):
    """Игрок запрашивает текущее состояние."""
    room = room_manager.get_room_by_socket(request.sid)
    if not room or not room.game_state:
        emit('error', {'message': 'No active game'})
        return
    
    player = room.players.get(request.sid)
    if not player:
        emit('error', {'message': 'Player not found'})
        return
    
    state = get_game_state_dict(room.game_state, player.name)
    emit('game_state', state)


# ==================== MAIN ====================

if __name__ == '__main__':
    os.makedirs('templates', exist_ok=True)
    os.makedirs('static/css', exist_ok=True)
    os.makedirs('static/js', exist_ok=True)
    
    print("=" * 60)
    print("  ВЕБ-СЕРВЕР 'ПЕРЕВОДНОЙ ДУРАК'")
    print("  Режимы: Одиночный (AI) и Multiplayer")
    print("=" * 60)
    print()
    print("Откройте в браузере: http://localhost:5000")
    print("Нажмите Ctrl+C для выхода")
    print()
    
    socketio.run(app, debug=False, host='0.0.0.0', port=5000, allow_unsafe_werkzeug=True)
