# AnomalyEventListResponse

Paginated anomaly event history — mirrors ``AuditLogListResponse``.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**items** | [**List[AnomalyEventRead]**](AnomalyEventRead.md) |  | 
**limit** | **int** |  | 
**offset** | **int** |  | 
**total** | **int** |  | 

## Example

```python
from pulsegrid_sdk.models.anomaly_event_list_response import AnomalyEventListResponse

# TODO update the JSON string below
json = "{}"
# create an instance of AnomalyEventListResponse from a JSON string
anomaly_event_list_response_instance = AnomalyEventListResponse.from_json(json)
# print the JSON string representation of the object
print(AnomalyEventListResponse.to_json())

# convert the object into a dict
anomaly_event_list_response_dict = anomaly_event_list_response_instance.to_dict()
# create an instance of AnomalyEventListResponse from a dict
anomaly_event_list_response_from_dict = AnomalyEventListResponse.from_dict(anomaly_event_list_response_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


