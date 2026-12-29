import panel316
import panel319
import follow325
import monitor325

class Research(panel319.Research):
    version='3.25'
    feed_module=follow325

if __name__=='__main__':
    panel316.ui.m=monitor325
    panel316.main(Research)
