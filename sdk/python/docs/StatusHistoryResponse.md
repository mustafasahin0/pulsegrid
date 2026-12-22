# StatusHistoryResponse

GET /public/status/{slug}/history — incidents grouped by month.  Only months with at least one incident are returned, newest month first. ``window_start`` is the first day of the oldest month in the requested window (incidents older than that are excluded).

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**brand_color** | **str** |  | [optional] 
**generated_at** | **datetime** |  | 
**months** | [**List[StatusArchiveMonth]**](StatusArchiveMonth.md) |  | [optional] [default to []]
**months_returned** | **int** |  | 
**org_name** | **str** |  | 
**org_slug** | **str** |  | 
**truncated** | **bool** |  | [optional] [default to False]
**window_start** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.status_history_response import StatusHistoryResponse

# TODO update the JSON string below
json = "{}"
# create an instance of StatusHistoryResponse from a JSON string
status_history_response_instance = StatusHistoryResponse.from_json(json)
# print the JSON string representation of the object
print(StatusHistoryResponse.to_json())

# convert the object into a dict
status_history_response_dict = status_history_response_instance.to_dict()
# create an instance of StatusHistoryResponse from a dict
status_history_response_from_dict = StatusHistoryResponse.from_dict(status_history_response_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


