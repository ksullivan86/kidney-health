// KH.pics (js/views/pics.js) for the page tests that load one view alone: no food has a photo.
export const noPhotos = { img: () => null, put: (host) => host, onFood: (host) => host, find() {}, findFood: async () => false,
  changed() {}, loaded() {}, offered: () => false };
// KH.foodSource (js/views/food_sources.js) for the same tests: no food needs a check.
export const noSources = { warn: () => null, byId: () => null, tag: () => null };
