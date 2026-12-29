"""3.27 reuses the local recorder, the 3.19 order preview and the 3.25 watch."""
import panel316
import panel325
import monitor325

class Research(panel325.Research):
    version='3.27'
    def __init__(self,root):
        super().__init__(root)
        self.file_note.configure(text='原回放按订单估算。四产物账号压力自动写入 Reports 下的 wax_focus 文件。')

if __name__=='__main__':
    Research.model.WAX_FOCUS=True
    panel316.ui.m=monitor325
    panel316.main(Research)
