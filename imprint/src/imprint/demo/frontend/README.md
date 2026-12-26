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

A row of the chart flashes red when its signal passes the outer lines, at ±40 µV, or ±160 µV for `EYE_VERTICAL`. To change this limit, edit `SPIKE_LIMIT` in `src/playback/drawSignals.js`. The part of the signal past the line stays red. This marks a high spike, often a blink, and says nothing about the decision.

A channel whose values are all NaN is reported on the playback screen as not available, and the other channels keep working.

The "Simulated data" label is in the top bar, which stays in place when the page scrolls.

## Status

Built:

- The participant screen, with its loading, empty and error states
- The playback screen, with Stop, Continue and the channel list

Not built yet:

- The result behind Show Result, which needs a reply defined in #49
