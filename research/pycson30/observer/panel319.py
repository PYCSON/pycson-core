"""Keep the observation store and run event diagnostics in the replay worker."""
import panel316
import panel317
import pulse319
import feed318


class Research(panel317.Research):
    version='3.19'
    model=pulse319
    feed_module=feed318

    def __init__(self,root):
        super().__init__(root)
        self.file_note.configure(text='13 系列只读观察。八九件补全与整炉重配见 Reports 下的 review319.json。')


if __name__=='__main__':
    panel316.main(Research)
