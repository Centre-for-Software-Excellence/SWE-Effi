"""Train Linear Regression model for Normalized Inference Time prediction"""

import pandas as pd
from sklearn.linear_model import LinearRegression
from sklearn.model_selection import train_test_split
import numpy as np
import pickle

df = pd.read_csv("./agentles-sweagent-gpt4omini-token-usage.csv")

X = df[['input_tokens', 'output_tokens']].to_numpy() 
Y = df['duration_seconds'].to_numpy()

# Split into train/test
X_train, X_test, y_train, y_test = train_test_split(X, Y, 
                                                    test_size=0.20, 
                                                    random_state=123,
                                                    shuffle=True)

# Create the linear regression model
model = LinearRegression(fit_intercept=True)

# Train the model
model.fit(X_train, y_train)

# Show learned coefficients and bias
print(f"Coefficients: {model.coef_}")
print(f"Bias (intercept): {model.intercept_}")

# Evaluate on test data
score = model.score(X_test, y_test)
print(f"R^2 on test set: {score:.2f}")

# Predict example
y_pred = model.predict(X_test)
print(f"Predictions on test set: {y_pred}")


with open('time_lr_model_r2_079_515k.pkl','wb') as f:
    pickle.dump(model, f)