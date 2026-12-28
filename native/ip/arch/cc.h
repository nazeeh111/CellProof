#pragma once
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#define LWIP_NO_UNISTD_H 0

// Darwin exposes byte-order macros in its standard headers.
#ifdef __APPLE__
#define LWIP_DONT_PROVIDE_BYTEORDER_FUNCTIONS 1
#endif
