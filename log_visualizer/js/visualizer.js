/**
 * Log Visualizer UI Controller for Переводной Дурак
 * Connects game replay engine with visual interface
 */

class LogVisualizer {
    constructor() {
        this.replay = new GameReplay();
        this.elements = {};
        this.init();
    }

    /**
     * Initialize the visualizer
     */
    init() {
        this.cacheElements();
        this.bindEvents();
        this.updateUIState();
    }

    /**
     * Cache DOM elements
     */
    cacheElements() {
        this.elements = {
            // File input
            fileInput: document.getElementById('log-file-input'),
            fileName: document.getElementById('file-name'),
            
            // Controls
            btnPlay: document.getElementById('btn-play'),
            btnPause: document.getElementById('btn-pause'),
            btnPrev: document.getElementById('btn-prev'),
            btnNext: document.getElementById('btn-next'),
            btnReset: document.getElementById('btn-reset'),
            speedSlider: document.getElementById('speed-slider'),
            speedValue: document.getElementById('speed-value'),
            
            // Progress
            stepCurrent: document.getElementById('step-current'),
            stepTotal: document.getElementById('step-total'),
            progressFill: document.getElementById('progress-fill'),
            
            // Info
            stepInfo: document.getElementById('step-info'),
            stepDescription: document.getElementById('step-description'),
            phaseBadge: document.getElementById('phase-badge'),
            trumpInfo: document.getElementById('trump-info'),
            trumpSuit: document.getElementById('trump-suit'),
            deckInfo: document.getElementById('deck-info'),
            deckCount: document.getElementById('deck-count'),
            
            // Game board
            tableCards: document.getElementById('table-cards'),
            transferChain: document.getElementById('transfer-chain'),
            availableRanks: document.getElementById('available-ranks'),
            discardedPile: document.getElementById('discarded-pile'),
            discardedCount: document.getElementById('discarded-count'),
            discardedTable: document.getElementById('discarded-table'),
            suitSpades: document.getElementById('suit-spades'),
            suitHearts: document.getElementById('suit-hearts'),
            suitDiamonds: document.getElementById('suit-diamonds'),
            suitClubs: document.getElementById('suit-clubs')
        };

        // Player elements
        this.elements.players = [];
        for (let i = 0; i < 4; i++) {
            this.elements.players.push({
                container: document.getElementById(`player-${i}`),
                name: document.querySelector(`#player-${i} .player-name`),
                cardCount: document.querySelector(`#player-${i} .player-card-count`),
                hand: document.querySelector(`#player-${i} .player-hand`),
                role: document.querySelector(`#player-${i} .player-role`)
            });
        }
    }

    /**
     * Bind event listeners
     */
    bindEvents() {
        // File input
        this.elements.fileInput.addEventListener('change', (e) => this.handleFileSelect(e));

        // Playback controls
        this.elements.btnPlay.addEventListener('click', () => this.play());
        this.elements.btnPause.addEventListener('click', () => this.pause());
        this.elements.btnPrev.addEventListener('click', () => this.prevStep());
        this.elements.btnNext.addEventListener('click', () => this.nextStep());
        this.elements.btnReset.addEventListener('click', () => this.reset());

        // Speed control
        this.elements.speedSlider.addEventListener('input', (e) => {
            const speed = parseFloat(e.target.value);
            this.elements.speedValue.textContent = speed.toFixed(1) + 'с';
            this.replay.setSpeed(speed);
        });

        // Replay callbacks
        this.replay.onStateChange = (state, event, index, total) => {
            this.renderState(state, event);
            this.updateProgress(index, total);
        };

        this.replay.onEvent = (type) => {
            this.updateUIState();
        };
    }

    /**
     * Handle file selection
     */
    handleFileSelect(event) {
        const file = event.target.files[0];
        if (!file) return;

        this.elements.fileName.textContent = file.name;

        const reader = new FileReader();
        reader.onload = (e) => {
            try {
                const content = e.target.result;
                this.loadLog(content);
            } catch (error) {
                console.error('Error loading log:', error);
                this.addLogEntry('error', 'Ошибка загрузки лога: ' + error.message);
            }
        };
        reader.readAsText(file);
    }

    /**
     * Load and parse log content
     */
    loadLog(content) {
        // Clear previous state
        this.replay.pause();
        
        // Load new log
        const result = this.replay.loadLog(content);
        
        if (result.totalSteps === 0) {
            this.elements.stepDescription.textContent = 'Ошибка загрзки лога';
            return;
        }

        this.elements.stepDescription.textContent = `Загружено: ${result.totalSteps} шагов`;
        
        // Reset to first step
        this.replay.reset();
        this.updateUIState();
        
        // Show trump info
        const firstState = this.replay.getCurrentState();
        if (firstState && firstState.trump) {
            this.elements.trumpInfo.style.display = 'flex';
            this.elements.trumpSuit.textContent = firstState.trump.suit;
            this.elements.trumpSuit.className = 'trump-suit ' + 
                (firstState.trump.suit === '♥' || firstState.trump.suit === '♦' ? 'red' : 'black');
        }
        
        this.elements.deckInfo.style.display = 'block';
    }

    /**
     * Playback controls
     */
    play() {
        this.replay.play();
        this.updateUIState();
    }

    pause() {
        this.replay.pause();
        this.updateUIState();
    }

    nextStep() {
        this.replay.nextStep();
        this.updateUIState();
    }

    prevStep() {
        this.replay.prevStep();
        this.updateUIState();
    }

    reset() {
        this.replay.reset();
        this.updateUIState();
    }

    /**
     * Update UI state based on replay status
     */
    updateUIState() {
        const isLoaded = this.replay.states.length > 0;
        const isPlaying = this.replay.isPlaying;
        
        // Enable/disable buttons
        this.elements.btnPlay.disabled = !isLoaded || isPlaying || !this.replay.canGoNext();
        this.elements.btnPause.disabled = !isLoaded || !isPlaying;
        this.elements.btnPrev.disabled = !isLoaded || !this.replay.canGoPrev();
        this.elements.btnNext.disabled = !isLoaded || !this.replay.canGoNext();
        this.elements.btnReset.disabled = !isLoaded || this.replay.currentIndex === 0;

        // Update play/pause button visibility
        if (isPlaying) {
            this.elements.btnPlay.style.display = 'none';
            this.elements.btnPause.style.display = 'flex';
        } else {
            this.elements.btnPlay.style.display = 'flex';
            this.elements.btnPause.style.display = 'none';
        }
    }

    /**
     * Update progress display
     */
    updateProgress(current, total) {
        this.elements.stepCurrent.textContent = current + 1;
        this.elements.stepTotal.textContent = total;
        this.elements.progressFill.style.width = this.replay.getProgress() + '%';
    }

    /**
     * Render current game state
     */
    renderState(state, event) {
        if (!state) return;

        // Update phase badge
        this.elements.phaseBadge.textContent = state.phaseName;
        this.elements.phaseBadge.className = 'phase-badge ' + state.phase;

        // Update deck count
        this.elements.deckCount.textContent = state.deckCount;

        // Update step info
        if (event) {
            this.elements.stepInfo.style.display = 'block';
            this.elements.stepDescription.textContent = event.description;
        }
        // Render players
        this.renderPlayers(state);

        // Render table
        this.renderTable(state);
    }

    /**
     * Render players
     */
    renderPlayers(state) {
        for (let i = 0; i < 4; i++) {
            const playerEl = this.elements.players[i];
            const player = state.players[i];
            
            if (!player) continue;

            // Update info
            playerEl.name.textContent = player.name;
            playerEl.cardCount.textContent = player.cardCount + ' карт';
            playerEl.role.textContent = '';

            // Update classes
            playerEl.container.classList.remove('attacker', 'defender', 'out', 'active');
            
            if (player.isOut) {
                playerEl.container.classList.add('out');
                playerEl.name.textContent = player.name + ' (ВЫШЕЛ)';
            } else if (player.isAttacker) {
                playerEl.container.classList.add('attacker');
            } else if (player.isDefender) {
                playerEl.container.classList.add('defender');
            }

            // Render hand (open cards for analysis)
            playerEl.hand.innerHTML = '';
            if (player.hand && player.hand.length > 0) {
                for (const card of player.hand) {
                    playerEl.hand.appendChild(this.createCardElement(card, state.trump));
                }
            } else if (!player.isOut) {
                // Show card backs if no open hand data but player has cards
                for (let c = 0; c < player.cardCount; c++) {
                    playerEl.hand.appendChild(this.createCardBackElement());
                }
            }
        }
    }

    /**
     * Render table
     */
    renderTable(state) {
        const tableCards = this.elements.tableCards;
        
        tableCards.innerHTML = '';

        // Show empty message if nothing on table
        if (state.table.attacking.length === 0 && state.table.beaten.length === 0) {
            tableCards.innerHTML = '<div class="empty-table">Стол пуст</div>';
        } else {
            // Render beaten pairs first (on the table)
            for (const pair of state.table.beaten) {
                const pairEl = document.createElement('div');
                pairEl.className = 'card-pair beaten';
                
                const attackerLabel = document.createElement('div');
                attackerLabel.className = 'attacker-label';
                attackerLabel.textContent = 'атака';
                pairEl.appendChild(attackerLabel);
                
                pairEl.appendChild(this.createCardElement(pair.attack, state.trump));
                pairEl.appendChild(this.createCardElement(pair.cover, state.trump));
                
                const defenderLabel = document.createElement('div');
                defenderLabel.className = 'defender-label';
                defenderLabel.textContent = 'отбой';
                pairEl.appendChild(defenderLabel);
                
                tableCards.appendChild(pairEl);
            }

            // Render attacking cards
            for (const card of state.table.attacking) {
                const pairEl = document.createElement('div');
                pairEl.className = 'card-pair attacking';
                
                pairEl.appendChild(this.createCardElement(card, state.trump));
                
                // Empty slot for cover
                const emptySlot = document.createElement('div');
                emptySlot.className = 'card';
                emptySlot.style.background = 'rgba(255,255,255,0.1)';
                emptySlot.style.border = '2px dashed rgba(255,255,255,0.3)';
                pairEl.appendChild(emptySlot);
                
                tableCards.appendChild(pairEl);
            }
        }

        // Render discarded pile (Бито) - cards that left the game in table format
        if (state.discarded && state.discarded.length > 0) {
            this.elements.discardedPile.style.display = 'flex';
            this.elements.discardedCount.textContent = state.discarded.length;
            
            // Initialize table cells if empty
            if (this.elements.suitSpades.children.length === 0) {
                this.initDiscardedTable(state.trump);
            }
            
            // Update table with discarded cards
            this.updateDiscardedTable(state.discarded, state.trump);
        } else {
            this.elements.discardedPile.style.display = 'none';
        }

        // Render transfer chain
        if (state.transferChain.length > 0) {
            this.elements.transferChain.style.display = 'flex';
            this.elements.transferChain.innerHTML = '';
            
            const label = document.createElement('span');
            label.textContent = 'Перевод: ';
            this.elements.transferChain.appendChild(label);
            
            for (let i = 0; i < state.transferChain.length; i++) {
                const nameEl = document.createElement('span');
                nameEl.textContent = state.transferChain[i];
                nameEl.style.fontWeight = 'bold';
                this.elements.transferChain.appendChild(nameEl);
                
                if (i < state.transferChain.length - 1) {
                    const arrow = document.createElement('span');
                    arrow.className = 'transfer-arrow';
                    arrow.textContent = '→';
                    this.elements.transferChain.appendChild(arrow);
                }
            }
        } else {
            this.elements.transferChain.style.display = 'none';
        }

        // Render available ranks
        if (state.availableRanks.length > 0) {
            this.elements.availableRanks.style.display = 'flex';
            this.elements.availableRanks.innerHTML = '';
            
            const label = document.createElement('span');
            label.textContent = 'Подкидывание: ';
            this.elements.availableRanks.appendChild(label);
            
            for (const rank of state.availableRanks) {
                const badge = document.createElement('span');
                badge.className = 'rank-badge';
                badge.textContent = rank;
                this.elements.availableRanks.appendChild(badge);
            }
        } else {
            this.elements.availableRanks.style.display = 'none';
        }
    }

    /**
     * Create card element
     */
    createCardElement(card, trump) {
        const cardEl = document.createElement('div');
        cardEl.className = `card ${card.isRed ? 'red' : 'black'}`;
        
        const rank = document.createElement('div');
        rank.className = 'card-rank';
        rank.textContent = card.rank;
        
        const suit = document.createElement('div');
        suit.className = 'card-suit';
        suit.textContent = card.suit;
        
        cardEl.appendChild(rank);
        cardEl.appendChild(suit);
        
        // Trump marker
        if (trump && card.suit === trump.suit) {
            const trumpMarker = document.createElement('div');
            trumpMarker.className = 'card-trump';
            trumpMarker.textContent = '★';
            cardEl.appendChild(trumpMarker);
        }
        
        return cardEl;
    }

    /**
     * Create card back element
     */
    createCardBackElement() {
        const cardEl = document.createElement('div');
        cardEl.className = 'card card-back';
        return cardEl;
    }

    /**
     * Initialize discarded cards table
     */
    initDiscardedTable(trump) {
        const ranks = ['6', '7', '8', '9', '10', 'J', 'Q', 'K', 'A'];
        
        // Create cells for each suit
        const suits = [
            { el: this.elements.suitSpades, suit: '♠' },
            { el: this.elements.suitHearts, suit: '♥' },
            { el: this.elements.suitDiamonds, suit: '♦' },
            { el: this.elements.suitClubs, suit: '♣' }
        ];
        
        for (const suit of suits) {
            suit.el.innerHTML = '';
            for (const rank of ranks) {
                const cell = document.createElement('div');
                cell.className = 'rank-cell';
                cell.dataset.rank = rank;
                cell.dataset.suit = suit.suit;
                cell.textContent = rank;
                suit.el.appendChild(cell);
            }
        }
    }

    /**
     * Update discarded cards table
     */
    updateDiscardedTable(discarded, trump) {
        // Reset all cells
        const allCells = this.elements.discardedTable.querySelectorAll('.rank-cell');
        allCells.forEach(cell => {
            cell.className = 'rank-cell';
            cell.style.opacity = '0.3';
        });
        
        // Mark discarded cards as filled
        for (const card of discarded) {
            const suitEl = this.getSuitElement(card.suit);
            if (suitEl) {
                const cell = suitEl.querySelector(`[data-rank="${card.rank}"]`);
                if (cell) {
                    cell.className = 'rank-cell filled ' + (card.isRed ? 'red' : 'black');
                    cell.style.opacity = '1';
                    
                    // Add trump marker
                    if (trump && card.suit === trump.suit) {
                        cell.style.background = 'rgba(241, 196, 15, 0.4)';
                        cell.style.borderColor = 'var(--accent-yellow)';
                    }
                }
            }
        }
    }

    /**
     * Get suit element by suit symbol
     */
    getSuitElement(suit) {
        switch (suit) {
            case '♠': return this.elements.suitSpades;
            case '♥': return this.elements.suitHearts;
            case '♦': return this.elements.suitDiamonds;
            case '♣': return this.elements.suitClubs;
            default: return null;
        }
    }

}

// Initialize on page load
document.addEventListener('DOMContentLoaded', () => {
    window.visualizer = new LogVisualizer();
});
