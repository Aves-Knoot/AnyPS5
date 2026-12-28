# libSceAjm.native

## add Unknown function info

- [MP3 format changes and retries](../../../core/libs/prx/libSceAjm.native/src/Ajm.cpp) (libSceAjm.native) - the host treats a sample rate change like a channel count change. Once the old format can produce no more PCM, the room check ignores its interpolation history. The history is discarded only when the decoder accepts the new format. The ratio and its per-sample change persist. This behavior has not been measured on PS5.
