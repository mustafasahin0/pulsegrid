# StatusDailyBucket


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**checks** | **int** |  | 
**var_date** | **str** |  | 
**downs** | **int** |  | 
**status** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.status_daily_bucket import StatusDailyBucket

# TODO update the JSON string below
json = "{}"
# create an instance of StatusDailyBucket from a JSON string
status_daily_bucket_instance = StatusDailyBucket.from_json(json)
# print the JSON string representation of the object
print(StatusDailyBucket.to_json())

# convert the object into a dict
status_daily_bucket_dict = status_daily_bucket_instance.to_dict()
# create an instance of StatusDailyBucket from a dict
status_daily_bucket_from_dict = StatusDailyBucket.from_dict(status_daily_bucket_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


