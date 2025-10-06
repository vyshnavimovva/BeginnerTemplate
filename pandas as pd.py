import pandas as pd
df = pd.DataFrame({'Name': ['A', 'B'], 'Age': [20, 30]})
avg = df['Age'].mean()
print = print(f"Average Age: {avg}")