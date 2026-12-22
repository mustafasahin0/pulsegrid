# AnomalyEvaluateResponse


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**events** | [**List[AnomalyEventRead]**](AnomalyEventRead.md) |  | 
**monitor_id** | **int** |  | 
**results** | [**List[AnomalyEvaluationResult]**](AnomalyEvaluationResult.md) |  | 

## Example

```python
from pulsegrid_sdk.models.anomaly_evaluate_response import AnomalyEvaluateResponse

# TODO update the JSON string below
json = "{}"
# create an instance of AnomalyEvaluateResponse from a JSON string
anomaly_evaluate_response_instance = AnomalyEvaluateResponse.from_json(json)
# print the JSON string representation of the object
print(AnomalyEvaluateResponse.to_json())

# convert the object into a dict
anomaly_evaluate_response_dict = anomaly_evaluate_response_instance.to_dict()
# create an instance of AnomalyEvaluateResponse from a dict
anomaly_evaluate_response_from_dict = AnomalyEvaluateResponse.from_dict(anomaly_evaluate_response_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


