"""统一业务错误码。未预期异常由全局处理器转成 INTERNAL_ERROR，详情不回传前端。"""


class BizError(Exception):
    def __init__(self, code, msg):
        self.code = code
        self.msg = msg
        super().__init__(msg)
