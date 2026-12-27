"""Keep the observation store and run event diagnostics in the replay worker."""
import panel316
import panel317
import pulse318
import feed318


class Research(panel317.Research):
    version='3.18'
    model=pulse318
    feed_module=feed318

    def __init__(self,root):
        super().__init__(root)
        self.file_note.configure(text='13 系列只读观察。配方与短时换料回放见 Reports 下的 review318.json。')


if __name__=='__main__':
    panel316.main(Research)
