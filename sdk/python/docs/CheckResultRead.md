# CheckResultRead


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**assertion_error** | **str** |  | [optional] 
**checked_at** | **datetime** |  | 
**error_message** | **str** |  | [optional] 
**id** | **int** |  | 
**latency_ms** | **int** |  | [optional] 
**monitor_id** | **int** |  | 
**region** | **str** |  | 
**ssl_expiry_days** | **int** |  | [optional] 
**status** | **str** |  | 
**status_code** | **int** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.check_result_read import CheckResultRead

# TODO update the JSON string below
json = "{}"
# create an instance of CheckResultRead from a JSON string
check_result_read_instance = CheckResultRead.from_json(json)
# print the JSON string representation of the object
print(CheckResultRead.to_json())

# convert the object into a dict
check_result_read_dict = check_result_read_instance.to_dict()
# create an instance of CheckResultRead from a dict
check_result_read_from_dict = CheckResultRead.from_dict(check_result_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


