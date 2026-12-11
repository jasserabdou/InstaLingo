// LocalStorage key for storing translations
const STORAGE_KEY = "instalingo-translations";

class TranslationHistoryService {
  constructor() {
    this.historyEventType = "translation-history";
  }

  onHistoryUpdate(callback) {
    this.onHistoryUpdateCallback = callback;
  }

  readHistory() {
    const storedData = localStorage.getItem(STORAGE_KEY);
    if (!storedData) {
      return [];
    }

    const translations = JSON.parse(storedData);
    if (!Array.isArray(translations)) {
      throw new Error("Stored translation history is not a list");
    }
    return translations;
  }

  async getTranslationHistory(userId, limit = 50, offset = 0) {
    let translations = this.readHistory();

    if (userId) {
      translations = translations.filter((item) => item.userId === userId);
    }

    translations.sort((a, b) => new Date(b.timestamp) - new Date(a.timestamp));
    const paginatedTranslations = translations.slice(offset, offset + limit);

    return {
      translations: paginatedTranslations,
      total: translations.length,
      hasMore: offset + limit < translations.length,
    };
  }

  async saveTranslation(translation) {
    // Create a copy with a proper ID if missing
    const translationToSave = {
      ...translation,
      id: translation.id || `tr_${Date.now()}`,
    };

    const allTranslations = this.readHistory();
    allTranslations.unshift(translationToSave);
    localStorage.setItem(STORAGE_KEY, JSON.stringify(allTranslations));

    return { success: true, translation: translationToSave };
  }

  deleteTranslationHistory(id) {
    // Delete from localStorage
    try {
      const storedData = localStorage.getItem(STORAGE_KEY);
      if (storedData) {
        const allTranslations = JSON.parse(storedData).filter(
          (item) => item.id !== id,
        );
        localStorage.setItem(STORAGE_KEY, JSON.stringify(allTranslations));
      }
    } catch (error) {
      // Just fail silently if localStorage is not available
    }

    return Promise.resolve({ success: true });
  }

  clearAllHistory(userId) {
    // Clear from localStorage (only for specified user)
    try {
      const storedData = localStorage.getItem(STORAGE_KEY);
      if (storedData) {
        const otherUsersTranslations = JSON.parse(storedData).filter(
          (item) => item.userId !== userId,
        );
        localStorage.setItem(
          STORAGE_KEY,
          JSON.stringify(otherUsersTranslations),
        );
      }
    } catch (error) {
      // Just fail silently if localStorage is not available
    }

    return Promise.resolve({ success: true });
  }
}

export const translationHistoryService = new TranslationHistoryService();
export default translationHistoryService;
