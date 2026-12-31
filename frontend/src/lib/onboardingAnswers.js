// What the owner told us at sign-up. The server has the answers; older browsers may still hold some typed before it did.
const KEY = "aimva_onboarding_answers";
const readLocalAnswers = () => { try { return JSON.parse(localStorage.getItem(KEY) || "{}"); } catch { return {}; } };

/** Server answers win; local ones fill gaps (e.g. typed before the endpoint existed). */
export const answersFrom = (status) => ({ ...readLocalAnswers(), ...(status?.answers || {}) });
