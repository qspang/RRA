"""Write the current consultation agreement list as an importable XLSX."""
import json
import sys

from xlsx_ledger import table_workbook_bytes


if __name__ == '__main__':
    data = json.load(sys.stdin)
    sys.stdout.buffer.write(
        table_workbook_bytes('协议清单', data['headers'], data['rows'], data['widths'])
    )
