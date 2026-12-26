# Imprint demo page

Front end of the examiner demo (issue #48), in React and plain JavaScript, built with Vite.

```bash
npm install
npm run dev      # development, with a mock API
npm run dev:api  # development, with the real Python program
npm run build    # static files in dist/, for the Python program to serve
npm run preview  # the built files, with the mock API
npm run lint
```

`npm run dev:api` opens the page on port 5174 and sends its requests to the address in `.env.api`. The Python program has to be running.

`mock/mockApi.js` stands in for the Python program and is never part of the build. Its values are generated. Open the page with `?mock=empty`, `many`, `people-error`, `session-error`, `signals-error`, `unknown-id`, `short`, `no-picture` or `no-channel` to see those situations.

The API sends only a `stimulus_id` for each picture. The drawings are the files in `src/stimuli/` with the same names. The current twelve are temporary: to change one, replace its file. A missing file shows "Picture unavailable" and playback continues.

Only `Pz` and the eye channels show red spike alerts. Their limits are at the top of `src/playback/drawSignals.js`:

- **`Pz`** flashes when the signal rises after a picture: its average 0.3 to 0.5 seconds after the picture is more than 10 µV (`PZ_RISE_UV`) above its average in the 0.2 seconds before it. The response stays marked in red. The rule is the same for every picture type. The `Pz` row is also drawn larger, at `PZ_SCALE_UV` instead of the API's `scale_uv`.
- **An eye channel** flashes when its signal passes the outer lines (`SPIKE_LIMIT`), at ±160 µV for `EYE_VERTICAL` and ±40 µV for `EYE_HORIZONTAL`. This is often a blink.

An alert is only a visual marker and says nothing about the decision.

A channel whose values are all NaN is reported on the playback screen as not available, and the other channels keep working.

The "Simulated data" label is in the top bar, which stays in place when the page scrolls.

## Status

Built:

- The participant screen, with its loading, empty and error states
- The playback screen, with Stop, Continue and the channel list

Not built yet:

- The result behind Show Result, which needs a reply defined in #49
