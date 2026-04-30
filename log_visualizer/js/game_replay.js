/**
 * Game Replay Engine for Переводной Дурак
 * Manages game state and playback
 */

class GameReplay {
    constructor() {
        this.parser = new LogParser();
        this.states = [];
        this.events = [];
        this.currentIndex = 0;
        this.isPlaying = false;
        this.playSpeed = 1.0;
        this.playTimer = null;
        this.onStateChange = null;
        this.onEvent = null;
    }

    /**
     * Load log file content
     */
    loadLog(content) {
        const result = this.parser.parse(content);
        this.events = result.events;
        this.states = result.states;
        this.currentIndex = 0;
        
        return {
            totalSteps: this.states.length,
            totalEvents: this.events.length,
            players: this.states.length > 0 ? this.states[0].players : []
        };
    }

    /**
     * Get current state
     */
    getCurrentState() {
        if (this.currentIndex >= 0 && this.currentIndex < this.states.length) {
            return this.states[this.currentIndex];
        }
        return null;
    }

    /**
     * Get current event
     */
    getCurrentEvent() {
        if (this.currentIndex >= 0 && this.currentIndex < this.events.length) {
            return this.events[this.currentIndex];
        }
        return null;
    }

    /**
     * Go to specific step
     */
    goToStep(index) {
        if (index < 0) index = 0;
        if (index >= this.states.length) index = this.states.length - 1;
        
        this.currentIndex = index;
        const state = this.getCurrentState();
        const event = this.getCurrentEvent();
        
        if (this.onStateChange) {
            this.onStateChange(state, event, this.currentIndex, this.states.length);
        }
        
        return { state, event, index: this.currentIndex };
    }

    /**
     * Go to next step
     */
    nextStep() {
        return this.goToStep(this.currentIndex + 1);
    }

    /**
     * Go to previous step
     */
    prevStep() {
        return this.goToStep(this.currentIndex - 1);
    }

    /**
     * Go to first step
     */
    reset() {
        return this.goToStep(0);
    }

    /**
     * Go to last step
     */
    goToEnd() {
        return this.goToStep(this.states.length - 1);
    }

    /**
     * Start auto-play
     */
    play() {
        if (this.isPlaying) return;
        if (this.currentIndex >= this.states.length - 1) {
            this.reset();
        }
        
        this.isPlaying = true;
        this.scheduleNextStep();
        
        if (this.onEvent) {
            this.onEvent('play');
        }
    }

    /**
     * Pause auto-play
     */
    pause() {
        this.isPlaying = false;
        if (this.playTimer) {
            clearTimeout(this.playTimer);
            this.playTimer = null;
        }
        
        if (this.onEvent) {
            this.onEvent('pause');
        }
    }

    /**
     * Toggle play/pause
     */
    togglePlay() {
        if (this.isPlaying) {
            this.pause();
        } else {
            this.play();
        }
        return this.isPlaying;
    }

    /**
     * Set playback speed (seconds per step)
     */
    setSpeed(speed) {
        this.playSpeed = speed;
    }

    /**
     * Schedule next step
     */
    scheduleNextStep() {
        if (!this.isPlaying) return;
        
        this.playTimer = setTimeout(() => {
            if (!this.isPlaying) return;
            
            if (this.currentIndex < this.states.length - 1) {
                this.nextStep();
                this.scheduleNextStep();
            } else {
                this.pause();
                if (this.onEvent) {
                    this.onEvent('ended');
                }
            }
        }, this.playSpeed * 1000);
    }

    /**
     * Check if can go to next step
     */
    canGoNext() {
        return this.currentIndex < this.states.length - 1;
    }

    /**
     * Check if can go to previous step
     */
    canGoPrev() {
        return this.currentIndex > 0;
    }

    /**
     * Get progress percentage
     */
    getProgress() {
        if (this.states.length === 0) return 0;
        return (this.currentIndex / (this.states.length - 1)) * 100;
    }

    /**
     * Get summary of game
     */
    getSummary() {
        if (this.states.length === 0) return null;
        
        const lastState = this.states[this.states.length - 1];
        const gameOverEvent = this.events.find(e => e.type === 'game_over');
        
        return {
            totalSteps: this.states.length,
            totalEvents: this.events.length,
            players: lastState.players.map(p => ({
                name: p.name,
                isOut: p.isOut,
                finalCards: p.cardCount
            })),
            loser: gameOverEvent ? gameOverEvent.loserName : null,
            trump: lastState.trump
        };
    }

    /**
     * Find interesting moments in game
     */
    findHighlights() {
        const highlights = [];
        
        for (let i = 0; i < this.events.length; i++) {
            const event = this.events[i];
            
            // Big attacks
            if (event.type === 'attack' && event.cards.length > 2) {
                highlights.push({ index: i, event, reason: 'Большая атака' });
            }
            
            // Transfers
            if (event.type === 'transfer') {
                highlights.push({ index: i, event, reason: 'Перевод' });
            }
            
            // Taking cards
            if (event.type === 'take' && event.cards.length > 3) {
                highlights.push({ index: i, event, reason: 'Большое взятие' });
            }
            
            // Player out
            if (event.type === 'player_out') {
                highlights.push({ index: i, event, reason: 'Игрок вышел' });
            }
            
            // Game over
            if (event.type === 'game_over') {
                highlights.push({ index: i, event, reason: 'Конец игры' });
            }
        }
        
        return highlights;
    }

    /**
     * Export current state for debugging
     */
    exportState() {
        const state = this.getCurrentState();
        return JSON.stringify(state, (key, value) => {
            if (value instanceof Map) {
                return Object.fromEntries(value);
            }
            return value;
        }, 2);
    }

    /**
     * Validate game consistency
     */
    validate() {
        const errors = [];
        
        // Check card counts
        for (let i = 0; i < this.states.length; i++) {
            const state = this.states[i];
            let totalCards = 0;
            
            // Cards in hands
            for (const player of state.players) {
                totalCards += player.cardCount;
            }
            
            // Cards on table
            totalCards += state.table.attacking.length;
            totalCards += state.table.beaten.length * 2;
            
            // Cards in deck
            totalCards += state.deckCount;
            
            // Should be 24, 36 or 52 depending on deck type
            const expectedCards = [24, 36, 52];
            if (!expectedCards.includes(totalCards)) {
                errors.push({
                    step: i,
                    message: `Некорректное количество карт: ${totalCards}`,
                    state: state
                });
            }
        }
        
        return {
            isValid: errors.length === 0,
            errors: errors
        };
    }
}

// Export for use in other modules
if (typeof module !== 'undefined' && module.exports) {
    module.exports = GameReplay;
}