# libSceFont

## change a string created from a default-form (0x10) text source

- [sceFontCreateString](../../../core/libs/prx/libSceFont/src/Text.cpp) direction selection was checked in a firmware 13.42 library harness only before a later glyph-stage failure for non-empty text. Only empty text completed. The default form (0x10) follows the first strong character outside isolates, falling back to left to right, and explicit forms keep their direction. Agreement between ICU bidi classes and the firmware for individual code points is unverified.
