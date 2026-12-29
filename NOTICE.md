# Source and dependency notices

The project license applies to original code, models, evidence and documentation. External compiler, runtime and library licenses remain with their respective authors.

- [MATIEC](https://github.com/beremiz/matiec/tree/dd35fae5004b5c678a8e31d0afe96fd504f7166b) is the GPL compiler used to build the author's ST. Its native C runtime has separate LGPL notices. Neither upstream source nor a linked native controller binary is included in the distribution. The bundled gallery uses the project's own WebAssembly ABI. The separate declaration parser and local Structured Text compiler emit WebAssembly directly for imported source.
- [lwIP](https://github.com/lwip-tcpip/lwip/tree/77dcd25a72509eb83f72b033d219b1d40cd8eb95) is a separately built BSD-licensed dependency. The captures contain only synthetic loopback traffic.
- IBM Plex Sans and IBM Plex Mono are included unchanged from the [IBM Plex repository](https://github.com/IBM/plex/tree/8b06138d4db20ddf4436d25717e9e6fe0be7ed7f). Copyright © 2017 IBM Corp. with Reserved Font Name "Plex". See the [SIL Open Font License](studio/fonts/LICENSE.txt). The offline HTML embeds the same fonts and notice.
- Optional validation used [occt-import-js](https://github.com/kovacsv/occt-import-js/tree/41e470890ae0f9dc69ac50ffd5fc73e03576f4eb), [MCAP](https://github.com/foxglove/mcap/tree/d17c595637fc9ce4ceb965904c59d5a222723e5f) and [linkedom](https://github.com/WebReflection/linkedom/tree/6e2ae0ca56adc00f9e6e7d35971f22d676a454ff). These libraries are not included.
