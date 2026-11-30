# 10-byte-order-mark

Tests that readers accept a byte order mark at the start of a file and ignore it.
All content files in this case are encoded with a leading UTF-8 BOM (EF BB BF).
The reader should strip the BOM and parse the content normally with no diagnostics.
