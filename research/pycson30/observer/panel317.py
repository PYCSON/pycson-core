"""3.17 shares the 3.16 observation store and maintains a separate replay cache."""
import panel316
import feed317
import fit317


class Research(panel316.Research):
    version='3.17'
    model=fit317
    feed_module=feed317

    def __init__(self,root):
        super().__init__(root)
        self.interval.configure(values=panel316.ui.INTERVALS[:1])
        self.file_note.configure(text='只读观察 13 系列。配方回放自动保存到 Reports 下的 review317.json。')


if __name__=='__main__':
    panel316.main(Research)
