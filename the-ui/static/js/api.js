const desktop = window.knowbaseDesktop;

function requireDesktop() {
  if (!desktop) {
    throw new Error("knowbaseDesktop bridge is unavailable (run inside Electron)");
  }
  return desktop;
}

export async function fetchBooks() {
  return requireDesktop().data.fetchBooks();
}

export async function fetchExtractions(bookId) {
  return requireDesktop().data.fetchExtractions(bookId);
}

export async function fetchToc(bookId) {
  return requireDesktop().data.fetchToc(bookId);
}

export async function resolvePdfSource(bookId) {
  return requireDesktop().data.resolvePdfSource(bookId);
}

export async function fetchDashboardSignals() {
  return requireDesktop().data.fetchDashboardSignals();
}
