import translationHistoryService from "./translationHistoryService";

describe("TranslationHistoryService", () => {
  beforeEach(() => {
    localStorage.clear();
  });

  afterEach(() => {
    jest.restoreAllMocks();
  });

  it("persists a translation so it can be loaded from history", async () => {
    const translation = {
      id: "translation-1",
      userId: "guest",
      sourceText: "hello",
      translatedText: "hola",
      timestamp: new Date().toISOString(),
    };

    await translationHistoryService.saveTranslation(translation);
    const history =
      await translationHistoryService.getTranslationHistory("guest");

    expect(history.translations).toEqual([translation]);
  });

  it("rejects when local storage cannot persist the translation", async () => {
    jest.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("storage unavailable");
    });

    await expect(
      translationHistoryService.saveTranslation({ sourceText: "hello" }),
    ).rejects.toThrow("storage unavailable");
  });
});
