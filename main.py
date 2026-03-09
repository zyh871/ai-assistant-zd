from core import AutoAnswerCore
from gui import AnswerGUI

if __name__ == "__main__":
    core = AutoAnswerCore()
    gui = AnswerGUI(core)
    gui.run()