// Feature switches that must match the backend.

// Face enhancement has no processor yet (issue #9): the option is hidden, the
// flag is never sent and nothing is charged for it. Turn on together with the
// backend's FACE_ENHANCE_AVAILABLE once a real face-restoration step exists.
export const FACE_ENHANCE_AVAILABLE = false;
