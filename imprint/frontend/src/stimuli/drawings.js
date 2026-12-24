// The API sends only a stimulus_id. The drawing is the file in this folder with that name,
// so replacing stimulus-0003.svg is enough to change that picture.
const files = import.meta.glob('./*.{svg,png,jpg,webp}', {
  eager: true,
  query: '?url',
  import: 'default',
})

const urls = Object.fromEntries(
  Object.entries(files).map(([path, url]) => [path.slice(2, path.lastIndexOf('.')), url]),
)

function loadImage(url) {
  return new Promise((resolve) => {
    const image = new Image()
    image.onload = () => resolve(true)
    image.onerror = () => resolve(false)
    image.src = url
  })
}

/**
 * Loads the drawings before playback starts, so that playback itself makes no requests.
 * Returns { stimulus_id: url }. A drawing that is missing or cannot be read is left out.
 */
export async function loadDrawings(pictures) {
  const ids = [...new Set(pictures.map((picture) => picture.stimulus_id))]
  const loaded = await Promise.all(ids.map((id) => id in urls && loadImage(urls[id])))
  return Object.fromEntries(ids.filter((_, i) => loaded[i]).map((id) => [id, urls[id]]))
}
