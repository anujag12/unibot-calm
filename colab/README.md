# UniBot in Google Colab

[![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/anujag12/unibot-calm/blob/main/colab/UniBot_Colab.ipynb)

The notebook installs and starts UniBot on Colab's GPU. You need your own free Rasa licence key, no other key.

1. Click the badge and choose a T4 GPU (Runtime > Change runtime type).
2. Get a free key on [Rasa's Developer Edition page](https://rasa.com/developer-edition/).
3. Add it in Colab Secrets (the key symbol on the left) as `RASA_LICENSE`, with notebook access on. Never type the key into a cell.
4. Choose **Runtime > Run all** and wait until step 6 says "UniBot is ready".
5. In step 7, click **Open UniBot** and log in, for example with `S1001` and `harbour-8887`. More logins stand next to the button.

If the key is missing, step 1 tells you how to add it. Step 8 shows and explains the most important code.

The setup on your own computer is in [`docs/SETUP.md`](../docs/SETUP.md).
