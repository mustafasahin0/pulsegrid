# AnomalyEventRead


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**baseline_mean** | **float** |  | 
**baseline_stddev** | **float** |  | 
**detected_at** | **datetime** |  | 
**id** | **int** |  | 
**monitor_id** | **int** |  | 
**observed_value** | **float** |  | 
**org_id** | **int** |  | 
**rule_id** | **int** |  | 
**status** | **str** |  | 
**z_score** | **float** |  | 

## Example

```python
from pulsegrid_sdk.models.anomaly_event_read import AnomalyEventRead

# TODO update the JSON string below
json = "{}"
# create an instance of AnomalyEventRead from a JSON string
anomaly_event_read_instance = AnomalyEventRead.from_json(json)
# print the JSON string representation of the object
print(AnomalyEventRead.to_json())

# convert the object into a dict
anomaly_event_read_dict = anomaly_event_read_instance.to_dict()
# create an instance of AnomalyEventRead from a dict
anomaly_event_read_from_dict = AnomalyEventRead.from_dict(anomaly_event_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


