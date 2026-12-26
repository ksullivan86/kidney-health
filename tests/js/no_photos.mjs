// KH.pics (js/views/pics.js) for the page tests that load one view alone: no food has a photo.
export const noPhotos = { img: () => null, put: (host) => host, onFood: (host) => host, find() {}, findFood: async () => false,
  changed() {}, loaded() {}, offered: () => false };
